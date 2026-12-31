#!/usr/bin/env python3
"""Tell Grafana that a scheduled workflow has just succeeded: heartbeat.py <workflow>

Grafana raises an alert when the last success is too old. That also catches a run that never started, which GitHub
reports nowhere. The rules are in rules.yaml.
"""

import base64
import json
import os
import sys
import time
import urllib.request

METRIC = "factory_job_success_timestamp_seconds"


def payload(workflow, now):
    point = {
        "asDouble": now,
        "timeUnixNano": str(int(now * 1e9)),
        "attributes": [{"key": "workflow", "value": {"stringValue": workflow}}],
    }
    service = {"key": "service.name", "value": {"stringValue": "software-factory"}}
    metrics = [{"name": METRIC, "gauge": {"dataPoints": [point]}}]
    return {
        "resourceMetrics": [{"resource": {"attributes": [service]}, "scopeMetrics": [{"metrics": metrics}]}]
    }


def main(workflow):
    endpoint = os.environ.get("OTLP_ENDPOINT")
    if not endpoint:
        print(
            "::warning::No heartbeat sent, because monitoring is not set up. See docs/runbooks/monitoring.md."
        )
        return
    login = f"{os.environ['OTLP_USER']}:{os.environ['OTLP_TOKEN']}"
    request = urllib.request.Request(
        f"{endpoint.rstrip('/')}/v1/metrics",
        data=json.dumps(payload(workflow, time.time())).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Basic {base64.b64encode(login.encode()).decode()}",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.loads(response.read() or b"{}")
    # OTLP answers 200 even when it drops the point.
    if int(answer.get("partialSuccess", {}).get("rejectedDataPoints", 0)):
        sys.exit("Grafana rejected the heartbeat.")
    print(f"Reported a success of {workflow}.")


if __name__ == "__main__":
    main(sys.argv[1])
