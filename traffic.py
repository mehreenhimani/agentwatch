"""
traffic.py — sends 100 test questions to the Bank Bot.

Mix of traffic (you can change the numbers below):
  70 normal          -> fast, good answers
   8 slow_retrieval  -> slow because the search index cache is cold (> 2 s)
   7 slow_llm        -> slow because the LLM provider is overloaded (> 2 s)
   5 llm_timeout     -> FAIL: LLM did not answer in time
   3 rate_limit      -> FAIL: LLM provider said "too many requests" (HTTP 429)
   7 hallucination   -> answer OK technically, but low evaluation score

At the end it prints trace IDs you can paste into Grafana to investigate.
"""

import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import httpx

BASE_URL = os.getenv("BOT_URL", "http://localhost:8000")
TOTAL = int(sys.argv[1]) if len(sys.argv) > 1 else 100

MIX = {"normal": 70, "slow_retrieval": 8, "slow_llm": 7, "llm_timeout": 5, "rate_limit": 3, "hallucination": 7}

QUESTIONS = [
    "How much is the overdraft fee?",
    "My debit card was stolen, what should I do?",
    "How long does a SEPA transfer take?",
    "What interest does the savings account pay?",
    "What do I need to open an account?",
    "How much down payment do I need for a mortgage?",
    "Do non-SEPA transfers cost money?",
    "Can I block my card in the app?",
]


def build_plan(total: int) -> list:
    plan = [s for s, n in MIX.items() for _ in range(n)]
    plan = (plan * (total // len(plan) + 1))[:total]
    random.shuffle(plan)
    return plan


def send(scenario: str) -> dict:
    q = random.choice(QUESTIONS)
    try:
        r = httpx.post(f"{BASE_URL}/ask", json={"question": q, "scenario": scenario}, timeout=30)
        data = r.json()
        data["http_status"] = r.status_code
    except Exception as exc:  # app not reachable
        data = {"http_status": 0, "error": str(exc)}
    data["scenario"] = scenario
    return data


def main():
    plan = build_plan(TOTAL)
    print(f"Sending {len(plan)} requests to {BASE_URL} ...")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(send, plan))

    ok = [r for r in results if r["http_status"] == 200]
    failed = [r for r in results if r["http_status"] != 200]
    slow = [r for r in ok if r.get("duration_s", 0) > 2]
    low = [r for r in ok if r.get("eval_score", 1) < 0.5]

    print("\n===== RESULT =====")
    print(f"Total: {len(results)} | OK: {len(ok)} | Failed: {len(failed)} | "
          f"Slow (>2 s): {len(slow)} | Low eval score (<0.5): {len(low)}")
    if failed and failed[0]["http_status"] == 0:
        print("App not reachable:", failed[0]["error"])
        return
    print("\nPaste one of these trace IDs into Grafana > Explore > Tempo:")
    for label, group in [("FAILED", failed), ("SLOW", slow), ("LOW SCORE", low)]:
        for r in group[:2]:
            print(f"  {label:9} trace_id={r.get('trace_id')}  scenario={r['scenario']}  "
                  f"duration={r.get('duration_s')}s  {r.get('message', '')}")


if __name__ == "__main__":
    main()
