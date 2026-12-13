"""
main.py — the sample AI app: "Bank Bot".

A customer asks a banking question -> the app answers with an LLM.
Each request goes through 4 steps, and each step becomes one SPAN in the trace:

    answer_banking_question          (the whole request = root span)
      ├── receive_question           (check the input)
      ├── retrieve_documents         (find helpful bank policy texts)
      ├── call_llm                   (ask the LLM to write the answer)
      └── evaluate_answer            (score the answer: is it grounded or a hallucination?)

By default the LLM is FAKE (LLM_MODE=fake) so it costs nothing.
To make testing easy, a request can ask for a "scenario" (slow, failing, ...).
"""

import logging
import os
import random
import re
import time
import uuid

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from opentelemetry import metrics, trace
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel

from telemetry import setup_telemetry

providers = setup_telemetry()
tracer = trace.get_tracer("agentwatch.bank_bot")
meter = metrics.get_meter("agentwatch.bank_bot")
log = logging.getLogger("bank_bot")

LLM_MODE = os.getenv("LLM_MODE", "fake")  # "fake" (free) or "openai" (costs money!)
MODEL = os.getenv("LLM_MODEL", "fake-gpt-mini" if LLM_MODE == "fake" else "gpt-4o-mini")

# Price list in US dollars per 1,000 tokens (example prices, used for the fake model too,
# so the dashboard shows realistic numbers — but in fake mode NO money is spent).
PRICE_INPUT_PER_1K = float(os.getenv("PRICE_INPUT_PER_1K", "0.00015"))
PRICE_OUTPUT_PER_1K = float(os.getenv("PRICE_OUTPUT_PER_1K", "0.0006"))

# ---------------- METRICS (numbers over time) ----------------
# Keep labels SMALL and FIXED (status, error_type, step...) -> low cardinality.
# Never use user_id, question text or request_id as a metric label!
requests_counter = meter.create_counter(
    "agentwatch.requests", description="Number of questions answered (ok or error)"
)
request_duration = meter.create_histogram(
    "agentwatch.request.duration", unit="s", description="End-to-end time per question"
)
step_duration = meter.create_histogram(
    "agentwatch.step.duration", unit="s", description="Time per pipeline step"
)
tokens_counter = meter.create_counter(
    "agentwatch.llm.tokens", description="LLM tokens used (input and output)"
)
cost_counter = meter.create_counter(
    "agentwatch.llm.cost_usd", description="LLM cost in US dollars"
)
eval_score_hist = meter.create_histogram(
    "agentwatch.eval.score", description="Answer quality score, 0 = hallucination, 1 = fully grounded"
)

# ---------------- A tiny fake "knowledge base" of bank policies ----------------
DOCUMENTS = [
    {"id": "DOC-001", "title": "Overdraft fees",
     "text": "The overdraft fee is 9.50 euro per month. Customers can set an overdraft limit up to 2000 euro in the app."},
    {"id": "DOC-002", "title": "Card blocking",
     "text": "If your debit card is lost or stolen, block it immediately in the app under Cards or call the 24/7 hotline."},
    {"id": "DOC-003", "title": "International transfers",
     "text": "SEPA transfers in euro are free and arrive within one business day. Non-SEPA transfers cost 15 euro."},
    {"id": "DOC-004", "title": "Savings account interest",
     "text": "The savings account pays 2.25 percent interest per year, paid monthly. There is no minimum balance."},
    {"id": "DOC-005", "title": "Opening an account",
     "text": "To open an account you need a valid ID document and a German address. Video identification takes about ten minutes."},
    {"id": "DOC-006", "title": "Mortgage basics",
     "text": "Mortgage rates depend on the loan term and the down payment. A down payment of at least 20 percent is recommended."},
]


class LLMTimeoutError(Exception):
    pass


class LLMRateLimitError(Exception):
    pass


class InvalidQuestionError(Exception):
    pass


class AskRequest(BaseModel):
    question: str
    # Only for testing: normal | slow_retrieval | slow_llm | llm_timeout | rate_limit | hallucination | empty
    scenario: str = "normal"


app = FastAPI(title="AgentWatch Bank Bot")


@app.on_event("shutdown")
def flush_telemetry():
    """When you stop the app (Ctrl + C), send the last telemetry before closing."""
    for provider in providers:
        provider.shutdown()


def words(text: str) -> set:
    return set(re.findall(r"[a-z0-9.]+", text.lower()))


def count_tokens(text: str) -> int:
    # Rough rule: 1 token ≈ 0.75 words. Good enough for a demo.
    return max(1, int(len(text.split()) / 0.75))


# ---------------- Step 1: receive question ----------------
def receive_question(req: AskRequest) -> str:
    with tracer.start_as_current_span("receive_question") as span:
        t0 = time.perf_counter()
        question = req.question.strip()
        span.set_attribute("question.length_chars", len(question))
        time.sleep(random.uniform(0.005, 0.02))
        if req.scenario == "empty" or len(question) < 3:
            raise InvalidQuestionError("Question is empty or too short")
        step_duration.record(time.perf_counter() - t0, {"step": "receive_question"})
        return question


# ---------------- Step 2: retrieve documents ----------------
def retrieve_documents(question: str, scenario: str) -> list:
    with tracer.start_as_current_span("retrieve_documents") as span:
        t0 = time.perf_counter()
        span.set_attribute("retrieval.index", "bank-policies-v1")
        if scenario == "slow_retrieval":
            # Simulated root cause: the search index cache was cold.
            span.set_attribute("retrieval.cache_hit", False)
            span.add_event("cache miss: loading vector index from disk")
            log.warning("Retrieval cache miss: vector index loaded from disk (slow)")
            time.sleep(random.uniform(2.2, 3.2))
        else:
            span.set_attribute("retrieval.cache_hit", True)
            time.sleep(random.uniform(0.05, 0.15))

        q = words(question)
        scored = sorted(DOCUMENTS, key=lambda d: len(q & words(d["text"] + " " + d["title"])), reverse=True)
        top = scored[:2]
        span.set_attribute("retrieval.documents_count", len(top))
        span.set_attribute("retrieval.document_ids", [d["id"] for d in top])
        step_duration.record(time.perf_counter() - t0, {"step": "retrieve_documents"})
        return top


# ---------------- Step 3: call the LLM ----------------
def fake_llm(question: str, docs: list, scenario: str) -> str:
    if scenario == "slow_llm":
        time.sleep(random.uniform(2.0, 3.0))  # provider is overloaded
    else:
        time.sleep(random.uniform(0.25, 0.7))
    if scenario == "llm_timeout":
        time.sleep(1.5)
        raise LLMTimeoutError("LLM provider did not respond within 1.5 s (timeout)")
    if scenario == "rate_limit":
        raise LLMRateLimitError("LLM provider returned HTTP 429: rate limit exceeded")
    if scenario == "hallucination":
        # Answer NOT based on the documents -> evaluation should catch it.
        return "Great news: our bank pays 25 percent bonus interest on all crypto deposits and waives every fee forever."
    return f"According to our policy '{docs[0]['title']}': {docs[0]['text']}"


def real_openai_llm(question: str, docs: list) -> str:
    """Only used when LLM_MODE=openai. WARNING: this costs real money per request."""
    import httpx

    api_key = os.environ["OPENAI_API_KEY"]  # read from .env, never written in code
    context = "\n".join(d["text"] for d in docs)
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": MODEL,
            "messages": [
                {"role": "system", "content": "Answer only from this bank policy context:\n" + context},
                {"role": "user", "content": question},
            ],
            "max_tokens": 150,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def call_llm(question: str, docs: list, scenario: str) -> tuple:
    with tracer.start_as_current_span("call_llm") as span:
        t0 = time.perf_counter()
        # Standard OpenTelemetry "GenAI" attribute names:
        span.set_attribute("gen_ai.system", "openai" if LLM_MODE == "openai" else "fake")
        span.set_attribute("gen_ai.request.model", MODEL)
        prompt = question + " " + " ".join(d["text"] for d in docs)
        try:
            if LLM_MODE == "openai" and scenario == "normal":
                answer = real_openai_llm(question, docs)
            else:
                answer = fake_llm(question, docs, scenario)
        finally:
            step_duration.record(time.perf_counter() - t0, {"step": "call_llm"})

        in_tok, out_tok = count_tokens(prompt), count_tokens(answer)
        cost = in_tok / 1000 * PRICE_INPUT_PER_1K + out_tok / 1000 * PRICE_OUTPUT_PER_1K
        span.set_attribute("gen_ai.usage.input_tokens", in_tok)
        span.set_attribute("gen_ai.usage.output_tokens", out_tok)
        span.set_attribute("agentwatch.cost_usd", round(cost, 8))
        tokens_counter.add(in_tok, {"token_type": "input", "model": MODEL})
        tokens_counter.add(out_tok, {"token_type": "output", "model": MODEL})
        cost_counter.add(cost, {"model": MODEL})
        return answer, cost


# ---------------- Step 4: evaluate the answer ----------------
def evaluate_answer(answer: str, docs: list) -> float:
    """Simple 'groundedness' check: how many answer words appear in the documents?
    1.0 = everything is supported by our documents, near 0 = likely hallucination."""
    with tracer.start_as_current_span("evaluate_answer") as span:
        t0 = time.perf_counter()
        time.sleep(random.uniform(0.02, 0.06))
        a = words(answer)
        d = words(" ".join(x["text"] + " " + x["title"] for x in docs)) | {"according", "to", "our", "policy"}
        score = round(len(a & d) / max(1, len(a)), 2)
        span.set_attribute("eval.method", "groundedness_word_overlap")
        span.set_attribute("eval.score", score)
        span.set_attribute("eval.passed", score >= 0.5)
        eval_score_hist.record(score, {"model": MODEL})
        if score < 0.5:
            log.warning("Low evaluation score %.2f: answer is probably a hallucination", score)
        step_duration.record(time.perf_counter() - t0, {"step": "evaluate_answer"})
        return score


# ---------------- The API endpoint ----------------
@app.post("/ask")
def ask(req: AskRequest):
    request_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()
    with tracer.start_as_current_span("answer_banking_question") as root:
        trace_id = format(root.get_span_context().trace_id, "032x")
        root.set_attribute("request.id", request_id)
        root.set_attribute("test.scenario", req.scenario)
        log.info("Question received (request_id=%s)", request_id)
        try:
            question = receive_question(req)
            docs = retrieve_documents(question, req.scenario)
            answer, cost = call_llm(question, docs, req.scenario)
            score = evaluate_answer(answer, docs)
            status, error_type = "ok", "none"
            body = {"answer": answer, "eval_score": score, "cost_usd": round(cost, 6)}
            code = 200
        except Exception as exc:  # the failing step's span is marked as ERROR automatically
            status, error_type = "error", type(exc).__name__
            # Mark the CURRENT child span (the step that failed) and the root as errors.
            root.record_exception(exc)
            root.set_status(Status(StatusCode.ERROR, str(exc)))
            log.error("Request failed in pipeline: %s: %s (request_id=%s)", error_type, exc, request_id)
            body = {"error": error_type, "message": str(exc)}
            code = 503 if isinstance(exc, (LLMTimeoutError, LLMRateLimitError)) else 400

        duration = time.perf_counter() - start
        root.set_attribute("agentwatch.status", status)
        attrs = {"status": status, "error_type": error_type, "model": MODEL}
        requests_counter.add(1, attrs)
        request_duration.record(duration, {"status": status})
        log.info("Request finished status=%s duration=%.2fs (request_id=%s)", status, duration, request_id)

    body.update({"request_id": request_id, "trace_id": trace_id, "duration_s": round(duration, 3)})
    return JSONResponse(body, status_code=code)


@app.get("/health")
def health():
    return {"status": "ok", "llm_mode": LLM_MODE}
