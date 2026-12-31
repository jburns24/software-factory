"""Runs the production collectors in a cluster, with a stand-in for Grafana Cloud, and judges what arrives there.

Everything is sent once at the start, because the collectors report once a minute. Each test then reads the result.
"""

import json
import re
import secrets
import shutil
import time

import pytest
import yaml
from grafana_stand_in import GrafanaStandIn, collector_image
from harness import REPOSITORY, run, wait_for
from visitors import Visitors

pytestmark = pytest.mark.golden_path

SAMPLE = REPOSITORY / "tests/golden_path/sample"
CHART = yaml.safe_load((REPOSITORY / "platform/charts/web-service/values.yaml").read_text())
APPS_ENDPOINT = CHART["platform"]["otlpEndpoint"]
AGENTS_ENDPOINT = "http://gateway.telemetry:14317"
CURL = "curlimages/curl@sha256:7e4453d5b75226300a567e6b7b865d8c0da503d1550bbf5cd57849d69c8d9d4c"

LINES = [
    "INFO started",
    "DEBUG tiny detail",
    '{"level":"debug","msg":"json detail"}',
    '{"level":30,"msg":"json information"}',
    "2026-01-01T00:00:00Z ERROR payment failed",
    'level=warn msg="nearly full"',
    'INFO 192.0.2.1 "GET /healthz HTTP/1.1" 200',
    'INFO 192.0.2.1 "GET /debug/errors HTTP/1.1" 200',
    "a line that says nothing about itself",
    "INFO login with password=hunter2 and Authorization: Bearer abc.def",
    "INFO connecting to postgres://admin:hunter2@db.example.com/app",
    'INFO request with Cookie: theme=dark; session="hunter2"; other=hunter2',
    *["INFO the same again"] * 500,
]

WORLD = """
apiVersion: v1
kind: Namespace
metadata: { name: shop, labels: { software-factory/golden-path: "true" } }
---
apiVersion: v1
kind: Pod
metadata: { name: web, namespace: shop, labels: { app: web } }
spec: { containers: [{ name: web, image: WEB_IMAGE }] }
---
apiVersion: v1
kind: Service
metadata: { name: web, namespace: shop }
spec: { selector: { app: web }, ports: [{ port: 80, targetPort: 8080 }] }
---
apiVersion: traefik.io/v1alpha1
kind: IngressRoute
metadata: { name: web, namespace: shop }
spec:
  entryPoints: [websecure]
  routes: [{ kind: Rule, match: Host(`shop.example.com`), services: [{ name: web, port: 80 }] }]
  tls: {}
---
apiVersion: v1
kind: Pod
metadata: { name: sender, namespace: shop }
spec: { containers: [{ name: sender, image: CURL_IMAGE, command: [sleep, infinity] }] }
---
apiVersion: v1
kind: Pod
metadata: { name: outsider, namespace: default }
spec: { containers: [{ name: sender, image: CURL_IMAGE, command: [sleep, infinity] }] }
---
apiVersion: v1
kind: Pod
metadata: { name: broken, namespace: shop }
spec: { containers: [{ name: broken, image: CURL_IMAGE, command: [sh, -c, exit 1] }] }
---
apiVersion: v1
kind: ConfigMap
metadata: { name: lines, namespace: shop }
data: { lines: "" }
---
apiVersion: v1
kind: Pod
metadata: { name: talker, namespace: shop }
spec:
  containers:
    - name: talker
      image: CURL_IMAGE
      command: [sh, -c, "cat /lines/lines; sleep infinity"]
      volumeMounts: [{ name: lines, mountPath: /lines }]
  volumes: [{ name: lines, configMap: { name: lines } }]
"""


def otlp_attributes(values: dict) -> list[dict]:
    return [{"key": key, "value": {"stringValue": value}} for key, value in values.items()]


def trace(name: str, milliseconds: int = 20, failed: bool = False, attributes: dict | None = None) -> dict:
    """One request, as a server reports it."""
    end = time.time_ns()
    return {
        "traceId": secrets.token_hex(16),
        "spanId": secrets.token_hex(8),
        "name": name,
        "kind": 2,
        "startTimeUnixNano": str(end - milliseconds * 1_000_000),
        "endTimeUnixNano": str(end),
        "status": {"code": 2} if failed else {},
        "attributes": otlp_attributes(attributes or {}),
    }


def failure_with_secrets() -> dict:
    """The places where a program could put a secret by accident."""
    attributes = {"url.query": "token=hunter2&page=2", "http.request.header.cookie": "a=b"}
    span = trace("GET /secret", failed=True, attributes=attributes)
    span["status"]["message"] = "no route to postgres://admin:hunter2@db.example.com"
    message = {"exception.message": "refused: password=hunter2"}
    span["events"] = [
        {"name": "exception", "timeUnixNano": span["endTimeUnixNano"], "attributes": otlp_attributes(message)}
    ]
    return span


def spans_request(service: str, spans: list[dict]) -> dict:
    resource = {"attributes": otlp_attributes({"service.name": service, "service.version": "v1"})}
    return {"resourceSpans": [{"resource": resource, "scopeSpans": [{"spans": spans}]}]}


def metrics_request(names: list[str]) -> dict:
    point = {"asInt": "1", "timeUnixNano": str(time.time_ns())}
    metrics = [{"name": name, "gauge": {"dataPoints": [point]}} for name in names]
    resource = {"attributes": otlp_attributes({"service.name": "shop-web"})}
    return {"resourceMetrics": [{"resource": resource, "scopeMetrics": [{"metrics": metrics}]}]}


class World:
    def __init__(self, nodes, grafana):
        self.nodes, self.grafana = nodes, grafana

    def send(self, signal: str, body: dict, pod=("shop", "sender"), endpoint: str = APPS_ENDPOINT) -> str:
        """Send from inside a pod, so that the network policy has its say. Returns the HTTP status."""
        namespace, name = pod
        return self.nodes.kubectl(
            *("-n", namespace, "exec", "-i", name, "--", "curl", "--silent", "--max-time", "10"),
            *("--output", "/dev/null", "--write-out", "%{http_code}", "--data-binary", "@-"),
            *("--header", "Content-Type: application/json", f"{endpoint}/v1/{signal}"),
            stdin=json.dumps(body),
            check=False,
        )


def install(nodes, grafana, folder) -> None:
    """Switch the export on as the runbook says, except that the secret is not sealed."""
    telemetry = folder / "telemetry"
    shutil.copytree(REPOSITORY / "platform/cluster/telemetry", telemetry)
    secret = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": "grafana-cloud-1"},
        "stringData": grafana.credentials,
    }
    (telemetry / "export/grafana-cloud.yaml").write_text(yaml.safe_dump(secret))
    kustomization = yaml.safe_load((telemetry / "kustomization.yaml").read_text())
    (telemetry / "kustomization.yaml").write_text(yaml.safe_dump({**kustomization, "components": ["export"]}))
    run("docker", "cp", telemetry, f"{nodes.server}:/tmp/telemetry")
    nodes.kubectl("apply", "--server-side", "--kustomize", "/tmp/telemetry")


@pytest.fixture(scope="session")
def world(nodes, tmp_path_factory):
    grafana = GrafanaStandIn(f"k3d-{nodes.name}")
    try:
        yield prepare(World(nodes, grafana), tmp_path_factory.mktemp("telemetry"))
    finally:
        print(nodes.kubectl("-n", "telemetry", "get", "pods", "-o", "wide", check=False))
        print(nodes.kubectl("-n", "telemetry", "logs", "ds/agent", "--tail=20", check=False))
        print(nodes.kubectl("-n", "telemetry", "logs", "deploy/gateway", "--tail=40", check=False))
        grafana.stop()


def prepare(world: World, folder) -> World:
    nodes = world.nodes
    image = nodes.build(SAMPLE, "v1")["components"]["web"]["image"]
    install(nodes, world.grafana, folder)
    wait_for("Traefik's resource types", nodes._traefik_ready, 180)
    nodes.kubectl("-n", "telemetry", "rollout", "status", "deploy/gateway", "--timeout=180s")
    nodes.kubectl("-n", "telemetry", "rollout", "status", "ds/agent", "--timeout=180s")
    nodes.kubectl("-n", "kube-system", "rollout", "status", "deploy/traefik", "--timeout=120s")
    manifests = [
        yaml.safe_load(part)
        for part in WORLD.replace("CURL_IMAGE", CURL)
        .replace("WEB_IMAGE", f"{image['repository']}@{image['digest']}")
        .split("\n---\n")
    ]
    for manifest in manifests:
        if manifest["kind"] == "ConfigMap":
            manifest["data"]["lines"] = "\n".join(LINES) + "\n"
    nodes.apply(yaml.safe_dump_all(manifests))
    for namespace, pod in (("shop", "web"), ("shop", "sender"), ("default", "outsider")):
        nodes.kubectl("-n", namespace, "wait", "--for=condition=Ready", f"pod/{pod}", "--timeout=120s")

    visitor = Visitors(nodes.port(443), "shop.example.com", "/")
    wait_for("the first page", lambda: visitor.request().status == 200, 30)
    for _ in range(20):
        visitor.request()

    # The network policy lets a new pod through a moment after it starts.
    wait_for("the gateway to answer", lambda: world.send("traces", spans_request("x", [])) == "200", 60)
    spans = [
        *(trace("GET /ok") for _ in range(400)),
        *(trace("GET /failed", failed=True) for _ in range(30)),
        *(trace("GET /slow", milliseconds=1500) for _ in range(5)),
        *(trace("GET /healthz", attributes={"url.path": "/healthz"}) for _ in range(20)),
        *(
            trace("GET /any", failed=True, attributes={"user_agent.original": "kube-probe/1.37"})
            for _ in range(20)
        ),
        failure_with_secrets(),
    ]
    assert world.send("traces", spans_request("shop-web", spans)) == "200"
    many = [trace(f"GET /item/{number}") for number in range(1000)]
    assert world.send("traces", spans_request("shop-careless", many)) == "200"
    names = ["app.orders", "http.server.request.duration", "k8s.node.condition"]
    assert world.send("metrics", metrics_request(names)) == "200"

    # A new count starts at zero, and has its value a minute later.
    counted = 'sum(traces_span_metrics_calls_total{job="shop-careless"})'
    wait_for("the count of requests", lambda: world.grafana.value(counted), 180)
    # The last things to arrive are what the collectors say about their own sending.
    size = "otelcol_exporter_queue_batch_send_size_bytes_sum"
    wait_for("a report about the reports", lambda: world.grafana.query(size), 240)
    wait_for(
        "every kind of metric",
        lambda: all(
            world.grafana.query(name)
            for name in ("traefik_service_requests_total", "k8s_node_condition", "container_cpu_usage")
        ),
        120,
    )
    wait_for("the joined lines", lambda: "INFO the same again" in talker(world), 90)
    return world


def talker(world: World) -> dict[str, dict]:
    return {
        log["body"]["stringValue"]: log
        for log in world.grafana.logs()
        if log["resource"].get("k8s.pod.name") == "talker"
    }


# --- the way in ---


def test_applications_reach_only_their_own_door(world):
    request = spans_request("x", [])
    assert world.send("traces", request) == "200"
    assert world.send("traces", request, endpoint=AGENTS_ENDPOINT) == "000"
    assert world.send("traces", request, pod=("default", "outsider")) == "000"


# --- traces ---


def test_errors_and_slow_requests_are_all_kept_and_the_rest_is_sampled(world):
    names = [span["name"] for span in world.grafana.spans()]
    assert names.count("GET /failed") == 30
    assert names.count("GET /slow") == 5
    assert 15 <= names.count("GET /ok") <= 70  # 40 expected.


def test_health_checks_leave_no_trace(world):
    assert not {"GET /healthz", "GET /any"} & {span["name"] for span in world.grafana.spans()}
    assert world.grafana.query('traces_span_metrics_calls_total{span_name="GET /healthz"}') == []


def test_requests_are_counted_before_sampling(world):
    calls = 'sum(traces_span_metrics_calls_total{job="shop-web", service_version="v1", span_name="%s"})'
    assert world.grafana.value(calls % "GET /ok") == 400
    assert world.grafana.value(calls % "GET /failed") == 30


def test_a_careless_span_name_cannot_use_up_the_series(world):
    assert world.grafana.value('count(traces_span_metrics_calls_total{job="shop-careless"})') <= 201
    assert world.grafana.value('sum(traces_span_metrics_calls_total{job="shop-careless"})') == 1000


# --- logs ---


def test_noise_is_dropped_and_repeats_are_joined(world):
    lines = talker(world)
    gone = {LINES[1], LINES[2], LINES[6]}
    assert set(lines).isdisjoint(gone)
    assert {LINES[0], LINES[3], LINES[4], LINES[5], LINES[7], LINES[8]} <= set(lines)
    same = [log for log in world.grafana.logs() if log["body"]["stringValue"] == "INFO the same again"]
    assert len(same) <= 2  # Two, if a minute ended in between.
    assert sum(int(log["attributes"]["log_count"]) for log in same) == 500


def test_a_line_knows_its_severity_and_its_service(world):
    lines = talker(world)
    severities = {line: lines[line].get("severityText") for line in (LINES[0], LINES[4], LINES[5], LINES[8])}
    assert severities == {LINES[0]: "INFO", LINES[4]: "ERROR", LINES[5]: "WARN", LINES[8]: None}
    assert lines[LINES[0]]["resource"]["service.name"] == "shop-talker"


def test_the_platform_reports_only_what_went_wrong(world):
    logs = [log for log in world.grafana.logs() if log["resource"].get("k8s.namespace.name") == "kube-system"]
    assert all(log.get("severityNumber", 0) in (0, 13, 17) for log in logs)


def test_kubernetes_warnings_arrive(world):
    """Kubernetes itself forgets them after an hour."""
    events = [log for log in world.grafana.logs() if log["resource"].get("k8s.object.kind") == "Pod"]
    assert any(log["resource"]["k8s.object.name"] == "broken" for log in events)
    assert {log.get("severityText") for log in events} <= {"WARN", "Warning"}


def test_no_secret_leaves_the_cluster(world):
    sent = "".join((world.grafana.folder / signal).read_text() for signal in ("logs", "traces"))
    assert "login with password=***" in sent
    assert "postgres://***@db.example.com" in sent
    assert "token=***&page=2" in sent
    assert "Cookie:***" in sent
    assert "no route to postgres://***@db" in sent
    assert "refused: password=***" in sent
    for secret in ("hunter2", "abc.def", "http.request.header.cookie"):
        assert secret not in sent


# --- metrics ---


def test_visits_are_counted_without_the_application_doing_anything(world):
    visits = 'sum(traefik_service_requests_total{service=~"shop-web-.*", code="200"})'
    assert world.grafana.value(visits) >= 20


def test_an_application_sends_only_its_own_metrics(world):
    assert world.grafana.value('app_orders{job="shop-web"}') == 1
    assert world.grafana.query('{job="shop-web", __name__=~"http_.*|k8s_.*"}') == []


def test_the_cluster_reports_what_the_alerts_ask_for(world):
    """Every metric in the rules exists under that name. tests/bootstrap checks those of Argo."""
    text = (REPOSITORY / "platform/monitoring/rules.yaml").read_text()
    pattern = r"\b(?:k8s|container|otelcol|traefik|traces)_\w+"
    names = {
        name
        for group in yaml.safe_load(text)["groups"]
        for rule in group["rules"]
        for name in re.findall(pattern, rule["expr"])
    }
    never_yet = {name for name in names if "send_failed" in name}  # Appears with the first failure.
    assert names - never_yet
    assert {name for name in names - never_yet if not world.grafana.query(name)} == set()
    assert (
        world.grafana.value('count(count by (node) (k8s_node_condition{condition="Ready", node!=""} == 1))')
        == 2
    )


def test_every_point_keeps_its_labels(world):
    """The collector once took the labels from all points of a resource but the first."""
    assert world.grafana.query('{__name__=~"k8s_node_.*", node=""}') == []
    assert world.grafana.query('{__name__=~"k8s_container_.*|container_.*", container=""}') == []


def test_every_dashboard_panel_shows_something(world):
    for file in (REPOSITORY / "platform/monitoring/dashboards").glob("*.yaml"):
        for panel in yaml.safe_load(file.read_text())["panels"]:
            for target in panel["targets"]:
                if panel["type"] != "logs":
                    # A rate needs two reports, and the tests do not wait for them.
                    promql = target["expr"].replace("$__rate_interval", "10m")
                    parts = re.sub(r"\b(?:rate|increase)\(", "last_over_time(", promql)
                    assert world.grafana.query(parts), f"{panel['title']}: {promql}"


def test_the_platform_alone_is_far_inside_the_budget(world):
    series = world.grafana.value('count({__name__!=""})')
    print(f"{series:.0f} series")
    assert series < 2000  # Of 7,000, most of them left to the applications.


# --- limits, last because it uses them up ---


def test_a_flood_of_errors_is_cut_off(world):
    """An application that fails at every request would otherwise use up a month of traces in days."""
    big = "x" * 20_000
    for _ in range(5):
        flood = [trace("GET /flood", failed=True, attributes={"detail": big}) for _ in range(100)]
        assert world.send("traces", spans_request("shop-flood", flood)) == "200"
    kept = lambda: sum(span["name"] == "GET /flood" for span in world.grafana.spans())
    wait_for("the first of the flood", kept, 60)
    time.sleep(15)
    # Of the 10 MB sent: the burst of 5 MB for errors, and a tenth of the rest under the limit for samples.
    assert 200 <= kept() <= 320
    calls = 'sum(traces_span_metrics_calls_total{job="shop-flood"})'
    wait_for("the full count", lambda: world.grafana.value(calls) == 500, 180)


def test_the_gateway_runs_without_credentials():
    """As it does until Grafana Cloud exists."""
    config = REPOSITORY / "platform/cluster/telemetry/gateway-config.yaml"
    run(
        *("docker", "run", "--rm", "--volume", f"{config}:/config.yaml:ro", "--env", "POD_NAME=x"),
        *(collector_image(), "validate", "--config=/config.yaml"),
    )
