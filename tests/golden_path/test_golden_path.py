"""Releases good and bad versions of the sample application, and watches them as its visitors do."""

import http.client
import shutil
import ssl
import subprocess
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from conftest import SAMPLE
from harness import wait_for

pytestmark = pytest.mark.golden_path

SEEN_IN_TIME = 30  # Seconds of errors that a canary's share of visitors may see at most.


class Visitors:
    """Two visitors of one path: one always new, one who comes back with the same cookie."""

    def __init__(self, port: int, host: str, path: str):
        self.port, self.host, self.path = port, host, path
        self.new, self.returning, self.cookie = [], [], None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._visit, daemon=True)

    def request(self, headers: dict | None = None):
        context = ssl._create_unverified_context()  # The test cluster has a self-signed certificate.
        connection = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=5, context=context)
        try:
            connection.request("GET", self.path, headers={"Host": self.host, **(headers or {})})
            response = connection.getresponse()
            response.read()
            return response
        finally:
            connection.close()

    def _ask(self, headers=None):
        try:
            response = self.request(headers)
            return time.monotonic(), response.status, response.getheader("X-Version"), response
        except OSError as error:
            return time.monotonic(), str(error), None, None

    def _visit(self):
        while not self._stop.wait(0.1):
            self.new.append(self._ask())
            self.returning.append(self._ask({"Cookie": self.cookie} if self.cookie else None))
            # Come back as a visitor of the new version, as soon as one is handed out.
            response = self.returning[-1][3]
            if response and (cookie := response.getheader("Set-Cookie")):
                self.cookie = cookie.split(";")[0] if response.getheader("X-Version") == "v2" else None

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join()

    @property
    def all(self):
        return sorted(self.new + self.returning, key=lambda visit: visit[0])

    @property
    def errors(self):
        return [visit for visit in self.all if visit[1] != 200]

    def summary(self) -> str:
        """What visitors got, in blocks of five seconds."""
        blocks = {}
        for at, status, version, _ in self.all:
            blocks.setdefault(int(at - self.all[0][0]) // 5 * 5, Counter())[status, version] += 1
        return "\n".join(f"{second:4} s {dict(counts)}" for second, counts in blocks.items())

    def versions(self, last_seconds: float | None = None):
        since = time.monotonic() - last_seconds if last_seconds else 0
        return {visit[2] for visit in self.all if visit[0] >= since}


class Outcome:
    """What a release did: how each component ended, and what its visitors saw."""

    def __init__(self, phases: dict, visitors: dict, rollouts: dict):
        self.phases, self.visitors, self.rollouts = phases, visitors, rollouts


def release_over_v1(harness, folder: Path, name: str, fault: str, components=("web", "room")) -> Outcome:
    """Release v1, then a v2 with a fault, in a copy of the sample application with its own name."""
    app = folder / name
    shutil.copytree(SAMPLE, app)
    for file in ("app.yaml", "values.yaml"):
        path = app / file
        path.write_text(
            path.read_text()
            .replace("name: sample", f"name: {name}")
            .replace("sample.example", f"{name}.example")
        )
    v1 = harness.build(app, "v1")
    v2 = harness.build(app, "v2", fault=fault)
    release = {
        "components": {key: (v2 if key in components else v1)["components"][key] for key in ("web", "room")}
    }

    harness.deploy(app, v1)
    for component in ("web", "room"):
        assert harness.wait_settled(name, component) == "Healthy"

    port = harness.port(443)
    web, room = (Visitors(port, f"{name}.example.com", path) for path in ("/", "/room"))
    # On a first release, Traefik learns of the new pods a moment after they are ready.
    for visitors in (web, room):
        wait_for(
            "the first answer", lambda visitors=visitors: visitors.request().status == 200, 30, every=0.2
        )
    with web, room:
        time.sleep(3)
        harness.deploy(app, release)
        phases = {component: harness.wait_settled(name, component) for component in ("web", "room")}
        time.sleep(6)  # What visitors get now is where they stay.
    rollouts = {component: harness.rollout(name, component) for component in ("web", "room")}
    outcome = Outcome(phases, {"web": web, "room": room}, rollouts)
    outcome.revert = lambda: harness.deploy(app, v1)
    return outcome


@pytest.fixture(scope="module")
def releases(harness, tmp_path_factory):
    """All releases run side by side, because most of their time is waiting."""
    folder = tmp_path_factory.mktemp("apps")
    with ThreadPoolExecutor() as pool:
        yield {
            "good": pool.submit(release_over_v1, harness, folder, "good", ""),
            "errors": pool.submit(release_over_v1, harness, folder, "errors", "errors"),
            "degrades": pool.submit(release_over_v1, harness, folder, "degrades", "degrades", ["web"]),
            "never-ready": pool.submit(release_over_v1, harness, folder, "never-ready", "never-ready"),
        }


def test_a_good_version_replaces_the_old_one_and_nobody_notices(releases):
    outcome = releases["good"].result()
    assert outcome.phases == {"web": "Healthy", "room": "Healthy"}
    for visitors in outcome.visitors.values():
        assert visitors.errors == [], visitors.summary()
        assert visitors.versions() == {"v1", "v2"}
        assert {visit[2] for visit in visitors.all[-20:]} == {"v2"}


def test_a_canary_moves_visitors_in_steps_and_each_stays_on_one_version(releases):
    web = releases["good"].result().visitors["web"]
    versions = [visit[2] for visit in web.new]
    mixed = versions[versions.index("v2") : len(versions) - versions[::-1].index("v1")]
    assert 0.1 < mixed.count("v2") / len(mixed) < 0.6
    returned = [visit[2] for visit in web.returning]
    assert "v1" not in returned[returned.index("v2") :]


@pytest.mark.parametrize("fault", ["errors", "never-ready"])
def test_a_broken_version_never_reaches_a_visitor(releases, fault):
    outcome = releases[fault].result()
    assert outcome.phases == {"web": "Degraded", "room": "Degraded"}
    for visitors in outcome.visitors.values():
        assert visitors.errors == [], visitors.summary()
        assert visitors.versions() == {"v1"}


def test_a_version_that_breaks_later_is_taken_away_from_its_visitors(releases):
    outcome = releases["degrades"].result()
    assert outcome.phases == {"web": "Degraded", "room": "Healthy"}
    web = outcome.visitors["web"]
    assert web.errors, "the canary was meant to reach some visitors before it broke"
    seconds = web.errors[-1][0] - web.errors[0][0]
    assert seconds < SEEN_IN_TIME, web.summary()
    # Everyone is back on the old version, also the visitor who held a cookie for the new one.
    assert "v2" in {visit[2] for visit in web.returning}
    assert {(visit[1], visit[2]) for visit in web.all[-20:]} == {(200, "v1")}


def test_reverting_git_after_a_rollback_makes_the_release_healthy(harness, releases):
    releases["errors"].result().revert()
    assert harness.wait_settled("errors", "web") == "Healthy"
    assert harness.wait_settled("errors", "room") == "Healthy"


def test_visitors_without_https_are_sent_to_it(harness, releases):
    releases["good"].result()
    site = Visitors(harness.port(443), "good.example.com", "/room")
    through_tunnel = site.request({"Cf-Visitor": '{"scheme":"http"}'})
    plain = http.client.HTTPConnection("127.0.0.1", harness.port(80), timeout=5)
    plain.request("GET", "/room", headers={"Host": "good.example.com"})
    for response in (through_tunnel, plain.getresponse()):
        assert response.status == 301
        assert response.getheader("Location") == "https://good.example.com:443/room"
    assert site.request({"Cf-Visitor": '{"scheme":"https"}'}).status == 200


STORAGE = """
apiVersion: v1
kind: PersistentVolumeClaim
metadata: { name: data, namespace: default }
spec: { accessModes: [ReadWriteOnce], resources: { requests: { storage: 1Mi } } }
"""
POD = """
apiVersion: v1
kind: Pod
metadata: {{ name: pod, namespace: good }}
spec:
  securityContext: {{ runAsNonRoot: true, seccompProfile: {{ type: RuntimeDefault }} }}
  containers:
    - name: app
      image: {image}
      resources: {{ limits: {limits} }}
      securityContext: {{ allowPrivilegeEscalation: false, capabilities: {{ drop: [ALL] }} }}
"""
DIGEST = "example@sha256:" + "0" * 64
NODE_PORT = """
apiVersion: v1
kind: Service
metadata: { name: open, namespace: good }
spec: { type: NodePort, ports: [{ port: 80 }] }
"""


@pytest.mark.parametrize(
    "manifest, complaint",
    [
        (STORAGE, "no persistent storage"),
        (POD.format(image="example:latest", limits="{ memory: 8Mi }"), "by digest"),
        (POD.format(image=DIGEST, limits="{ cpu: 1 }"), "memory limit"),
        (NODE_PORT, "with a route"),
        (POD.format(image=DIGEST, limits="{ memory: 8Mi }"), None),
    ],
    ids=["storage", "image tag", "no memory limit", "node port", "allowed pod"],
)
def test_policies(harness, releases, manifest, complaint):
    releases["good"].result()
    if complaint is None:
        harness.apply(manifest, "--dry-run=server")
        return
    with pytest.raises(subprocess.CalledProcessError) as error:
        harness.apply(manifest, "--dry-run=server", quiet=True)
    assert complaint in error.value.stderr
