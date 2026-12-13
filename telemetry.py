"""
telemetry.py — sets up OpenTelemetry for AgentWatch and sends everything
DIRECTLY to Grafana Cloud (no Docker, no local collector).

In simple words: this file creates three "senders":
  1. a TRACE sender  (the story of each request, step by step)
  2. a METRIC sender (numbers: latency, tokens, cost, errors)
  3. a LOG sender    (text messages: "question received", "LLM failed", ...)

All three send their data with the OTLP protocol to your Grafana Cloud
OTLP endpoint. The address and the secret key are read from the file .env
(which is never shared). Nothing secret is written in this code.
"""

import logging
import os
import sys
from pathlib import Path
from urllib.parse import unquote

from dotenv import load_dotenv
from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

# Load settings and secrets from the .env file next to this code.
ENV_FILE = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_FILE)

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "agentwatch-bank-bot")


def read_grafana_cloud_settings():
    """Reads the endpoint and the auth header from .env and checks them.
    Returns (endpoint, headers_dict). Stops with a clear message if something is missing."""
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip().rstrip("/")
    raw_headers = os.getenv("OTEL_EXPORTER_OTLP_HEADERS", "").strip()

    problems = []
    if not ENV_FILE.exists():
        problems.append("The file .env does not exist. Run:  cp .env.example .env")
    if not endpoint.startswith("https://") or "PASTE" in endpoint:
        problems.append("OTEL_EXPORTER_OTLP_ENDPOINT is missing in .env "
                        "(it looks like https://otlp-gateway-prod-eu-west-2.grafana.net/otlp)")
    if not raw_headers.startswith("Authorization=") or "PASTE" in raw_headers:
        problems.append("OTEL_EXPORTER_OTLP_HEADERS is missing in .env "
                        "(it starts with Authorization=Basic ...)")
    if problems:
        print("\n[AgentWatch] Grafana Cloud is not configured yet:")
        for p in problems:
            print("  -", p)
        print("See README.md, Part 2.\n")
        sys.exit(1)

    # Grafana shows the header as "Authorization=Basic xxxxx" (sometimes "Basic%20xxxxx").
    # We turn it into a proper header here, so both versions work.
    key, value = raw_headers.split("=", 1)
    headers = {key.strip(): unquote(value).strip()}
    return endpoint, headers


def setup_telemetry():
    endpoint, headers = read_grafana_cloud_settings()

    # "Resource" = the name tag that is attached to ALL telemetry from this app.
    resource = Resource.create(
        {
            "service.name": SERVICE_NAME,
            "service.version": "1.1.0",
            "deployment.environment": os.getenv("APP_ENV", "local-demo"),
        }
    )

    # ---------- 1. TRACES -> Grafana Cloud Traces (Tempo) ----------
    # Sampling: keep this % of traces. 1.0 = keep 100% (good for a demo).
    sample_ratio = float(os.getenv("TRACE_SAMPLE_RATIO", "1.0"))
    tracer_provider = TracerProvider(
        resource=resource, sampler=ParentBased(TraceIdRatioBased(sample_ratio))
    )
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces", headers=headers))
    )
    trace.set_tracer_provider(tracer_provider)

    # ---------- 2. METRICS -> Grafana Cloud Metrics (Prometheus/Mimir) ----------
    # Histogram "buckets" decide how precisely we can measure p50/p95 latency.
    # We add a bucket exactly at 2 seconds because our SLO is "under 2 s".
    views = [
        View(instrument_name="agentwatch.request.duration",
             aggregation=ExplicitBucketHistogramAggregation([0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5, 10])),
        View(instrument_name="agentwatch.step.duration",
             aggregation=ExplicitBucketHistogramAggregation([0.05, 0.1, 0.25, 0.5, 1, 1.5, 2, 3, 5, 10])),
        View(instrument_name="agentwatch.eval.score",
             aggregation=ExplicitBucketHistogramAggregation([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])),
    ]
    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics", headers=headers),
        export_interval_millis=15000,  # send every 15 s (small = stays well inside the free tier)
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[reader], views=views)
    metrics.set_meter_provider(meter_provider)

    # ---------- 3. LOGS -> Grafana Cloud Logs (Loki) ----------
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{endpoint}/v1/logs", headers=headers))
    )
    set_logger_provider(logger_provider)
    # Every normal Python log line is now ALSO sent to Grafana Cloud,
    # with the trace_id attached automatically.
    logging.getLogger().addHandler(LoggingHandler(level=logging.INFO, logger_provider=logger_provider))
    logging.getLogger().setLevel(logging.INFO)

    print(f"[AgentWatch] Sending traces, metrics and logs to {endpoint}")
    return tracer_provider, meter_provider, logger_provider
