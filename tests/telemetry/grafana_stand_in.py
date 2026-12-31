"""Stands in for Grafana Cloud: takes OTLP with a password, keeps logs and traces in files, and answers PromQL.

Metrics go to a real Prometheus, which names them as Grafana Cloud does. So a query that works here works there.
"""

import json
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

import yaml
from harness import REPOSITORY, run, wait_for

USER, TOKEN = "1234", "made-up"
PROMETHEUS = "prom/prometheus:v3.17.0@sha256:a6f2ddb4d32d78318cb4b13444db5bc15121785be19b74599ae1067a9a20761c"


def collector_image() -> str:
    """The same collector that the cluster runs."""
    [image] = yaml.safe_load((REPOSITORY / "platform/cluster/telemetry/kustomization.yaml").read_text())[
        "images"
    ]
    return f"{image['name']}@{image['digest']}"


CONFIG = {
    "extensions": {"basic_auth": {"htpasswd": {"inline": f"{USER}:{TOKEN}"}}},
    "receivers": {
        "otlp": {
            "protocols": {
                "http": {
                    "endpoint": "0.0.0.0:4318",
                    "auth": {"authenticator": "basic_auth"},
                    **{
                        f"{signal}_url_path": f"/otlp/v1/{signal}" for signal in ("metrics", "logs", "traces")
                    },
                }
            }
        }
    },
    "exporters": {
        "file/logs": {"path": "/out/logs", "flush_interval": "1s"},
        "file/traces": {"path": "/out/traces", "flush_interval": "1s"},
        "otlp_http": {"metrics_endpoint": "http://localhost:9090/api/v1/otlp/v1/metrics"},
    },
    "service": {
        "extensions": ["basic_auth"],
        "pipelines": {
            "logs": {"receivers": ["otlp"], "exporters": ["file/logs"]},
            "traces": {"receivers": ["otlp"], "exporters": ["file/traces"]},
            "metrics": {"receivers": ["otlp"], "exporters": ["otlp_http"]},
        },
    },
}


class GrafanaStandIn:
    def __init__(self, network: str):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)
        (self.folder / "config.yaml").write_text(yaml.safe_dump(CONFIG))
        self.containers = []
        try:
            prometheus = self._start(
                *("--network", network, "--publish", "127.0.0.1::9090", PROMETHEUS),
                *("--config.file=/dev/null", "--web.enable-otlp-receiver"),
            )
            self._start(
                *("--network", f"container:{prometheus}", "--user", "0", "--volume", f"{self.folder}:/out"),
                *(collector_image(), "--config=/out/config.yaml"),
            )
            address = json.loads(run("docker", "inspect", prometheus))[0]
            self.address = address["NetworkSettings"]["Networks"][network]["IPAddress"]
            self.port = run("docker", "port", prometheus, "9090/tcp").splitlines()[0].rsplit(":", 1)[1]
            wait_for("Prometheus", self._ready, 60)
        except BaseException:
            self.stop()
            raise

    def _start(self, *args) -> str:
        self.containers.append(run("docker", "run", "--detach", *args).strip())
        return self.containers[-1]

    def _ready(self) -> bool:
        try:
            return self.query("vector(1)") != []
        except OSError:
            return False

    @property
    def credentials(self) -> dict[str, str]:
        endpoint = f"http://{self.address}:4318/otlp"
        return {"OTLP_ENDPOINT": endpoint, "OTLP_USER": USER, "OTLP_TOKEN": TOKEN}

    def query(self, promql: str) -> list[dict]:
        url = f"http://127.0.0.1:{self.port}/api/v1/query?query={urllib.parse.quote(promql)}"
        with urllib.request.urlopen(url, timeout=10) as answer:
            return json.load(answer)["data"]["result"]

    def value(self, promql: str) -> float | None:
        found = self.query(promql)
        return float(found[0]["value"][1]) if found else None

    def _records(self, signal: str, outer: str, inner: str, items: str):
        file = self.folder / signal
        for line in file.read_text().splitlines() if file.exists() else []:
            for resource in json.loads(line)[outer]:
                shared = attributes(resource["resource"])
                for scope in resource[inner]:
                    for item in scope[items]:
                        yield {**item, "resource": shared, "attributes": attributes(item)}

    def logs(self) -> list[dict]:
        return list(self._records("logs", "resourceLogs", "scopeLogs", "logRecords"))

    def spans(self) -> list[dict]:
        return list(self._records("traces", "resourceSpans", "scopeSpans", "spans"))

    def stop(self) -> None:
        for container in self.containers:
            run("docker", "rm", "--force", container, check=False)
        self.containers = []
        # The files belong to root, because the collector wrote them.
        self._folder.cleanup()


def attributes(holder: dict) -> dict:
    return {item["key"]: next(iter(item["value"].values()), None) for item in holder.get("attributes", [])}
