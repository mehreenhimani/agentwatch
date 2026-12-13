# AgentWatch — LLM Observability with OpenTelemetry and Grafana Cloud (no Docker)

A small AI "Bank Bot" that answers banking questions, instrumented with OpenTelemetry.
It sends traces, metrics and logs **directly to Grafana Cloud (free tier)**.
On your Mac you only run Python. **No Docker.**

> 💶 **Cost: €0.** Grafana Cloud Free needs no credit card, and Free accounts are never billed.
> If you go over the free limits, extra data is simply dropped, not charged.
> ⚠️ **The only ways to spend money in this guide** (each one is also marked where it appears):
> 1. clicking **Upgrade / Start Pro trial / Add payment method** in Grafana Cloud → **don't**;
> 2. setting `LLM_MODE=openai` with a real OpenAI key → **don't**, keep `LLM_MODE=fake`.

---

## What changed compared to the Docker version

```
 BEFORE (Docker)                              NOW (Grafana Cloud)
 Your Mac: app + Collector + Prometheus       Your Mac: app only (Python)
           + Tempo + Loki + Grafana                │ OTLP over HTTPS, with your private key
                                                   ▼
                                     ┌────────── Grafana Cloud (free) ──────────┐
                                     │ OTLP endpoint (ingestion)                 │
                                     │  → Metrics (Prometheus/Mimir) → Traces    │
                                     │    (Tempo) → Logs (Loki)      (storage)   │
                                     │  → Grafana: Explore, dashboard, alert     │
                                     │                              (querying)   │
                                     └───────────────────────────────────────────┘
```
In 5 lines:
1. The Bank Bot creates traces, metrics and logs with the **OpenTelemetry SDK**.
2. It sends them over HTTPS to your stack's **OTLP endpoint** (this is ingestion; no local collector needed).
3. Grafana Cloud stores them: metrics in **Prometheus (Mimir)**, traces in **Tempo**, logs in **Loki**.
4. You query them in **Grafana**: Explore, the AgentWatch dashboard, the SLO and the alert.
5. Every log line carries the **trace_id**, so you can jump from a chart → a trace → its logs.

Files:
```
agentwatch/
├── README.md              this guide
├── .env.example           template for your private settings (setup.sh copies it to .env)
├── .gitignore             keeps .env (your key) out of GitHub
├── setup.sh               one-time setup: private Python environment + libraries
├── check_connection.py    tests your Grafana Cloud key BEFORE you start
├── start.sh               starts the Bank Bot on http://localhost:8000
├── send_traffic.sh        sends 100 test requests
├── main.py                the Bank Bot (4 traced steps, metrics, logs)
├── telemetry.py           OpenTelemetry setup → Grafana Cloud
├── traffic.py             the test traffic mix
├── requirements.txt       Python libraries
└── grafana/dashboards/agentwatch.json   the dashboard to import
```

---

## Part 1 — Sign up for Grafana Cloud Free and create your stack

*(Grafana changes button names sometimes. If a name is a little different, look for the closest one.)*

1. Go to **grafana.com** and click **Create free account** (or **Get started for free**).
2. Sign up with your email, Google or GitHub. **No credit card is asked.** If a page ever asks for card details, stop — that is a paid plan.
3. Grafana asks you to create a **stack**. A stack = your own private Grafana + metrics + logs + traces storage.
   - **Stack name / URL:** for example `mehreen-agentwatch` → your Grafana will be at `https://mehreen-agentwatch.grafana.net`.
   - **Region:** choose a **Europe** region (good for EU data protection).
4. Click **Create stack** / **Launch** and wait 1–2 minutes.
5. Grafana may show a "Get started" wizard. You can skip it or close it.

> ⚠️ **Money warning:** you will see buttons like **Upgrade**, **Start Pro trial** or **Add payment method**. Do **not** click them. Everything in this guide works on Free.

---

## Part 2 — Find the OTLP endpoint, create the key, and store it safely

### 2a. Get the endpoint and create the token
1. Go to **grafana.com** → sign in → **My Account** (the Grafana Cloud Portal).
2. In your organization **Overview**, find your stack (`mehreen-agentwatch`).
3. On the stack page, find the **OpenTelemetry** tile and click **Configure**.
4. You see the **OTLP endpoint** (looks like `https://otlp-gateway-prod-eu-west-2.grafana.net/otlp`) and an **Instance ID** (a number).
5. Under **Password / API Token**, click **Generate now** (or **Create token**).
   Give it a name: `agentwatch`. Click **Create token**.
6. Grafana now shows a box called **Environment variables**, for example:
   ```
   export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
   export OTEL_EXPORTER_OTLP_ENDPOINT="https://otlp-gateway-prod-eu-west-2.grafana.net/otlp"
   export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Basic%20MTIzNDU2Om...(long text)..."
   ```
   The long text after `Basic` is your **Instance ID + token**, encoded. **This is your secret key.**
7. **Copy the ENDPOINT line and the HEADERS line now.** The token is shown only once.
   (If you lose it: just create a new token the same way.)

*Alternative path inside your Grafana:* Menu → **Connections** → **Add new connection** → **OpenTelemetry (OTLP)** → follow the same token steps.

### 2b. Where the key goes — and where it must NEVER go
✅ **Only here:** the file **`.env`** in the `agentwatch` folder, on your Mac.
❌ **Never** in `main.py`, `telemetry.py` or any other code file.
❌ **Never** on GitHub, LinkedIn, in a screenshot, an email, or a chat message (also not to me).

Why this is safe:
- The code only *reads* the key: `os.getenv("OTEL_EXPORTER_OTLP_HEADERS")`. The key itself is not in the code.
- `.env` is listed in `.gitignore`, so Git never uploads it.
- Files starting with a dot are hidden in Finder, so you don't share it by accident.

If a key ever leaks: grafana.com → My Account → **Access Policies** → find the `agentwatch` token → **Delete**. Then create a new one (step 2a).

---

## Part 3 — Install and run on your Mac (code changes already done)

**What I changed in the code for you:**
- `telemetry.py` sends traces, metrics and logs **directly to the Grafana Cloud OTLP endpoint**, using the endpoint and key from `.env`. It works with both `Basic ` and `Basic%20` (Grafana's Python tip), and it stops with a clear message if something is missing.
- Metrics are sent every 15 seconds (was 5), which uses even less of the free tier.
- `main.py` now sends the last telemetry when you stop the app (Ctrl + C).
- **New:** `check_connection.py` tests your key without sending any real data. Also new: the simple scripts `setup.sh`, `start.sh` and `send_traffic.sh`.
- The dashboard now lets you pick your Grafana Cloud data sources at the top.
- All Docker files were removed.

### Steps (about 10 minutes)
1. **Unzip:** Finder → **Downloads** → double-click `agentwatch.zip`. A folder `agentwatch` appears.
2. **Open Terminal:** press **Cmd + Space**, type `Terminal`, press **Enter**.
3. **Check Python** (macOS usually has it):
   ```
   python3 --version
   ```
   You should see `Python 3.9` or newer. If macOS shows a popup **"…requires the command line developer tools"**, click **Install**. It's free, from Apple, and takes a few minutes. Then run the line again.
4. **Go into the folder:**
   ```
   cd ~/Downloads/agentwatch
   ```
5. **One-time setup** (creates a private Python environment *inside this folder only*, plus your `.env` file):
   ```
   bash setup.sh
   ```
6. **Put your key in `.env`:**
   ```
   open -e .env
   ```
   TextEdit opens. Replace the two lines that say `PASTE_YOUR_..._HERE` with the **ENDPOINT** and **HEADERS** lines you copied in Part 2.
   (You can paste them with or without the word `export`; both work.) Keep `LLM_MODE=fake`. Save with **Cmd + S** and close.
7. **Test the connection:**
   ```
   .venv/bin/python check_connection.py
   ```
   You want to see ✅ three times: `traces`, `metrics`, `logs`.
   If you see ❌ `key rejected (401)`, the HEADERS line is wrong or incomplete → copy it again.
8. **Start the Bank Bot** (leave this window open):
   ```
   bash start.sh
   ```
   You see `Sending traces, metrics and logs to https://otlp-gateway-...`.
   Optional: open http://localhost:8000/docs → **POST /ask** → **Try it out** → **Execute**.
9. **Send 100 test requests.** Open a **second** Terminal window (**Cmd + N**), then:
   ```
   cd ~/Downloads/agentwatch
   bash send_traffic.sh
   ```
   It takes ~30 seconds, then prints a summary and some **trace IDs** (keep this window open, you'll use them in Part 7).
10. **Stop** the bot later: in the first window press **Ctrl + C**.

> ⚠️ **Money warning:** only if you change `LLM_MODE=openai` and add an `OPENAI_API_KEY` in `.env` does the bot call the real OpenAI API, and **that costs money per request**. Keep `fake`.

**Free-tier usage of this test:** about 100 metric series (the free limit is 10,000) and well under 1 MB of logs and traces (the free limit is 50 GB per month). Data is kept for 14 days.

---

## Part 4 — Check in Grafana Cloud that your telemetry arrived (Explore)

Open your Grafana: `https://<your-stack>.grafana.net` → Menu (☰) → **Explore**.
Wait 1–2 minutes after sending traffic. At the top-left there is a **data source** dropdown.

**Metrics**
1. Data source: the one ending in **`-prom`** (for example `grafanacloud-mehreenagentwatch-prom`).
2. Click **Code** (instead of Builder) and type: `sum(agentwatch_requests_total)`
3. Click **Run query** → you should see **100**.
   Try also: `sum by (error_type) (agentwatch_requests_total{status="error"})` → `LLMTimeoutError 5`, `LLMRateLimitError 3`.

**Traces**
1. Data source: the one ending in **`-traces`**.
2. Query type **Search** → Service name **agentwatch-bank-bot** → **Run query** → a list of traces.
   Or use **TraceQL**: `{resource.service.name="agentwatch-bank-bot" && status=error}` → the 8 failed requests.

**Logs**
1. Data source: the one ending in **`-logs`**.
2. Click **Code** and type: `{service_name="agentwatch-bank-bot"}` → **Run query** → the log lines.
   Only errors: `{service_name="agentwatch-bank-bot"} | severity_text="ERROR"`

If you see all three: ingestion ✅, storage ✅, querying ✅.

---

## Part 5 — Import the dashboard (or build a panel yourself)

### Import (2 minutes)
1. Menu → **Dashboards** → **New** → **Import**.
2. Click **Upload dashboard JSON file** and choose `agentwatch/grafana/dashboards/agentwatch.json`.
3. Click **Import**. The dashboard **AgentWatch — LLM Observability** opens.
4. At the top you see 3 dropdowns: **Metrics / Traces / Logs data source**. Check they show your `-prom`, `-traces` and `-logs` data sources (change them if not).
5. Time range (top right): **Last 30 minutes**. Click ⭐ to save it as a favorite.

### What's on it
| Section | Panels | Main query (PromQL) |
|---|---|---|
| Traffic and speed | Requests per minute | `sum(rate(agentwatch_requests_total[1m])) * 60` |
| | Latency p50 / p95 | `histogram_quantile(0.95, sum by (le) (rate(agentwatch_request_duration_seconds_bucket[1m])))` |
| | Time per step (p95) | same, `by (le, step)` on `agentwatch_step_duration_seconds_bucket` |
| Cost and tokens | Total cost, Average cost per request, Total requests, Tokens/min | `sum(agentwatch_llm_cost_usd_total) / sum(agentwatch_requests_total{status="ok"})` |
| Errors and quality | Error rate (red above 5%), Errors by type, Evaluation score | `sum(rate(agentwatch_requests_total{status="error"}[1m])) / sum(rate(agentwatch_requests_total[1m]))` |
| SLO (99% under 2 s) | SLO compliance, Error budget remaining, Error budget burned | good = `agentwatch_request_duration_seconds_bucket{status="ok",le="2"}` ÷ all requests |
| Investigate | Slow/failed traces table, Warning & error logs | TraceQL and LogQL |

**SLO in simple words:** "good" request = successful **and** faster than 2 s. Target: 99% good → 1% may be bad = the **error budget**.
Error budget remaining = `1 − (share of bad requests ÷ 1%)`. At 0%, the budget is used up.

### Build one panel yourself (to learn)
1. On the dashboard: **Edit** → **Add** → **Visualization**.
2. Data source: your `-prom`. Click **Code**, paste `sum(rate(agentwatch_requests_total[1m])) * 60`.
3. Right side: Title `My requests per minute`, Unit `requests/min (rpm)`.
4. Click **Back to dashboard** → **Save dashboard**.

### What it should show after the 100 test requests (from my test run; yours will be similar)
- Requests: **100** total; error rate ≈ **8%** 🔴 (`LLMTimeoutError` 5, `LLMRateLimitError` 3)
- Latency: p50 ≈ **0.7 s**, p95 ≈ **3–4 s** 🔴 (above the 2 s line)
- Cost: total ≈ **$0.0027** (simulated; fake mode spends nothing), ≈ $0.00003 per request
- Evaluation: average ≈ **0.96**, **7%** of answers below 0.5 (hallucinations)
- SLO compliance ≈ **76%** 🔴, error budget remaining **0%** 🔴 — broken on purpose by the test mix
- Investigate table: **23** slow or failed traces

---

## Part 6 — Create one alert rule (error rate or latency)

1. Menu → **Alerting** → **Alert rules** → **+ New alert rule**.
2. **1. Enter alert rule name:** `AgentWatch: error rate > 5% or p95 > 2s`
3. **2. Define query and alert condition:**
   - Data source: your **`-prom`**. Click **Code** and paste:
     ```
     (
       (sum(rate(agentwatch_requests_total{status="error"}[5m])) / sum(rate(agentwatch_requests_total[5m]))) > bool 0.05
     )
     or on()
     (
       histogram_quantile(0.95, sum by (le) (rate(agentwatch_request_duration_seconds_bucket[5m]))) > bool 2
     )
     ```
     (Result = **1** when something is wrong, **0** when fine.)
   - **Alert condition / Threshold:** `IS ABOVE` **0**.
   - Click **Preview** → it should show **Firing** right after your test traffic.
4. **3. Add folder and labels:** Folder → **New folder** `AgentWatch`. Label `severity = warning`.
5. **4. Set evaluation behavior:** Evaluation group → **New evaluation group** `agentwatch`, every **1m**. Pending period **1m**.
6. **5. Configure notifications:** Contact point → the default email contact point (sends to your account email — free).
7. **6. Add annotations:** Summary: `Bank Bot is unhealthy: too many errors or too slow`.
8. Click **Save rule and exit**.

Test it: run `bash send_traffic.sh` again. After about 1–2 minutes the rule shows **Firing** (Alerting → Alert rules), and you get an email. About 5 minutes after the traffic stops, it goes back to **Normal**.

Simpler version (only error rate): use just
`sum(rate(agentwatch_requests_total{status="error"}[5m])) / sum(rate(agentwatch_requests_total[5m]))` with threshold `IS ABOVE 0.05`.

---

## Part 7 — Open one slow or failed trace and find the root cause

### A failed request
1. **Notice:** dashboard *Error rate* is red (≈8% > 5%), and the alert is firing.
2. **Narrow down:** *Errors by type* → the biggest is `LLMTimeoutError`. So the problem is in the LLM step.
3. **Open one example:** in the table *Slow (> 2 s) or failed traces*, click a **Trace ID**.
   (Or: Explore → `-traces` data source → **TraceQL** → paste the trace ID from `send_traffic.sh`, e.g. the line `FAILED … scenario=llm_timeout`.)
4. **Read the waterfall** (one bar per step; longer bar = more time):
   ```
   answer_banking_question   2.03 s  ❌ error
     ├─ receive_question     0.01 s  ✓
     ├─ retrieve_documents   0.07 s  ✓
     └─ call_llm             2.0 s   ❌ error   ← the red bar
   ```
   Receive and retrieve are fast. `call_llm` is red and long. `evaluate_answer` is missing → the request stopped at the LLM.
5. **Click the `call_llm` span:** attribute `gen_ai.request.model = fake-gpt-mini`; under **Events → exception**:
   `LLMTimeoutError: LLM provider did not respond within 1.5 s (timeout)`.
6. **See the logs of this request:** click **Logs for this span** (if your stack shows it), or go to Explore → `-logs` and run:
   `{service_name="agentwatch-bank-bot"} | trace_id="PASTE_TRACE_ID"`
   → `ERROR Request failed in pipeline: LLMTimeoutError …`
7. **Root cause:** the LLM provider is too slow and hits our 1.5 s timeout.
   **Fix ideas (product decision):** retry with backoff, fall back to a smaller model, cache answers to frequent questions, or talk to the provider about capacity.

### A slow request
Open a `SLOW … scenario=slow_retrieval` trace (≈3 s): `retrieve_documents` takes ≈2.8 s, while `call_llm` takes ≈0.5 s.
Click the span: `retrieval.cache_hit = false`, event **"cache miss: loading vector index from disk"**.
→ Root cause: cold search index. Fix: warm the cache when the app starts.

### A low-quality (hallucinated) answer
Explore → `-traces` → TraceQL: `{ span.eval.score < 0.5 }` → open a trace → `evaluate_answer` shows `eval.score ≈ 0.28`, `eval.passed = false`.
The answer talks about "25 percent bonus interest on crypto", which is in no bank document → **hallucination**.

---

## Troubleshooting
| Problem | Fix |
|---|---|
| `Grafana Cloud is not configured yet` | Fill the two lines in `.env` (Part 3, step 6). |
| `key rejected (HTTP 401)` | HEADERS line incomplete or old token. Create a new token, copy the full line. |
| `address not found (404)` | ENDPOINT must end with `/otlp` (no `/v1/traces`). |
| Explore shows nothing | Wait 2 minutes; set time range to *Last 30 minutes*; check the right data source (`-prom`, `-traces`, `-logs`). |
| Dashboard panels say "No data" | Check the 3 data source dropdowns at the top of the dashboard. |
| `command not found: python3` | Run `xcode-select --install` (free, Apple), then try again. |

---

## 7 words with one example each
| Word | Simple meaning | Example in AgentWatch |
|---|---|---|
| **OpenTelemetry** | Free, vendor-neutral standard for creating and sending telemetry. | Moving from Docker to Grafana Cloud changed only the *address* in `.env` and `telemetry.py`. The app's spans and metrics stayed the same. |
| **Distributed tracing** | Following one request through all its steps/services. | receive → retrieve → LLM → evaluate, with time per step. |
| **Span** | One step in a trace, with duration, status and details. | `call_llm`: 0.3 s, OK, `gen_ai.usage.input_tokens = 58`. |
| **Cardinality** | Number of different values of a metric label. High = expensive. | `status` has 2 values → good. `request_id` as a label would make a new series per request and eat the free tier's 10k series. |
| **Sampling** | Keeping only some traces to save cost. | `TRACE_SAMPLE_RATIO=0.1` keeps 10% of traces; metrics still count 100%. |
| **SLO** | Measurable reliability promise. | 99% of requests succeed in under 2 s. |
| **Error budget** | The amount of "bad" the SLO allows. | 1% of 10,000 requests = 100 may be slow/failed. |

## CV / LinkedIn (3 lines)
- Built **AgentWatch**, an LLM observability product for a banking Q&A assistant, instrumented end to end with **OpenTelemetry** (traces, metrics, logs) and **distributed tracing** across retrieval, LLM call and answer evaluation.
- Implemented **telemetry ingestion/storage/querying** via the OTLP endpoint into **Grafana** Cloud (Prometheus/Mimir, Tempo, Loki), tracking p50/p95 latency, token cost per request, error rate and hallucination score.
- Defined **SLOs** (99% of requests < 2 s) with error-budget tracking and alerting, and used trace-to-log correlation to find root causes of LLM timeouts, slow retrieval and hallucinations.
