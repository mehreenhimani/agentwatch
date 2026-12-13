"""
check_connection.py — tests your Grafana Cloud settings BEFORE you start the app.

It sends one tiny, empty message to each of the 3 Grafana Cloud addresses
(traces, metrics, logs) and tells you in plain words if it worked.
It does not send any real data, and it never prints your secret key.
"""

import httpx

from telemetry import read_grafana_cloud_settings

endpoint, headers = read_grafana_cloud_settings()
print(f"Testing Grafana Cloud endpoint: {endpoint}\n")

all_ok = True
for signal in ["traces", "metrics", "logs"]:
    url = f"{endpoint}/v1/{signal}"
    try:
        r = httpx.post(url, content=b"", timeout=15,
                       headers={**headers, "Content-Type": "application/x-protobuf"})
        code = r.status_code
    except Exception as exc:
        print(f"  {signal:8} ❌ could not connect: {exc}")
        all_ok = False
        continue
    if code in (200, 202, 204):
        print(f"  {signal:8} ✅ OK (Grafana Cloud accepted the key)")
    elif code in (401, 403):
        print(f"  {signal:8} ❌ key rejected (HTTP {code}). Check OTEL_EXPORTER_OTLP_HEADERS in .env, "
              "and that the token has write permission for metrics, logs and traces.")
        all_ok = False
    elif code == 404:
        print(f"  {signal:8} ❌ address not found (HTTP 404). Check OTEL_EXPORTER_OTLP_ENDPOINT ends with /otlp")
        all_ok = False
    else:
        print(f"  {signal:8} ⚠️  unexpected answer HTTP {code}: {r.text[:120]}")
        all_ok = False

print("\nAll good — you can start the app with:  bash start.sh" if all_ok
      else "\nPlease fix the problem above, then run this check again.")
