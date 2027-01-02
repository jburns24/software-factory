"""Rebuilds the cluster from nothing with the production script, and releases to it only by changing Git.

The tests tell one story and run in order. `good` and `bad` are two copies of the sample application.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml
from git_server import serve
from harness import CURL_IMAGE, REPOSITORY, TEST_PLATFORM, Harness, run, tool, wait_for
from visitors import Visitors

pytestmark = pytest.mark.golden_path

SAMPLE = REPOSITORY / "tests/golden_path/sample"
CERTIFICATE = "platform/cluster/sealed-secrets/sealing-cert.pem"
REVERTED_WITHIN = 60  # Seconds in which a manual edit has to be gone, without anyone asking for it.


class Factory:
    """A copy of this repository with its own main branch, and the cluster that follows it."""

    def __init__(self, harness: Harness, folder: Path):
        self.harness, self.folder, self.key = harness, folder / "checkout", folder / "sealing.key"
        self.kubectl_command = harness.kubectl_command(folder)
        served = folder / "served"
        run("git", "init", "--quiet", "--bare", "--initial-branch=main", served / "factory.git")
        self.server = serve(served)
        for file in run(
            "git", "-C", REPOSITORY, "ls-files", "-co", "--exclude-standard", "platform", "delivery"
        ).splitlines():
            if (REPOSITORY / file).exists() and not file.startswith("delivery/apps/"):
                (self.folder / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(REPOSITORY / file, self.folder / file)
        run("git", "init", "--quiet", "--initial-branch=main", self.folder)
        self.git("remote", "add", "origin", served / "factory.git")
        port = self.server.server_address[1]
        self.set_production(repository=f"http://host.k3d.internal:{port}/factory.git")

    def git(self, *args) -> str:
        return run(
            *("git", "-C", self.folder, "-c", "user.name=test", "-c", "user.email=test@example.com"), *args
        )

    def merge(self, what: str) -> str:
        """Put everything in the checkout on main, and return the commit."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", what)
        self.git("push", "--quiet", "origin", "main")
        return self.git("rev-parse", "HEAD").strip()

    def set_production(self, **values) -> None:
        file = self.folder / "delivery/production/release.yaml"
        release = yaml.safe_load(file.read_text())
        release["data"].update(values)
        file.write_text(yaml.safe_dump(release))

    def promote(self, commit: str) -> None:
        self.set_production(commit=commit)
        self.merge(f"Promote {commit}")

    def look_now(self) -> None:
        """What Argo CD does by itself every few minutes."""
        self.harness.kubectl(
            *("-n", "argocd", "annotate", "application", "production", "--overwrite"),
            "argocd.argoproj.io/refresh=normal",
        )

    def bootstrap(self, *args, check: bool = True) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [sys.executable, self.folder / "platform/bootstrap/bootstrap.py", *args, "--key", self.key],
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "KUBECTL": str(self.kubectl_command)},
        )
        print(result.stdout, result.stderr)
        assert not check or result.returncode == 0, result.stdout + result.stderr
        return result

    def get(self, *args) -> dict:
        return json.loads(self.harness.kubectl("get", *args, "-o", "json"))

    def add_app(self, name: str, release: dict) -> None:
        """An application's folder as production has it, with its secret sealed on this machine."""
        app = self.folder / "delivery/apps" / name
        app.mkdir(parents=True)
        for file in ("app.yaml", "values.yaml"):
            text = (SAMPLE / file).read_text()
            (app / file).write_text(
                text.replace("name: sample", f"name: {name}").replace("sample.example", f"{name}.example")
            )
        secret = yaml.safe_load((SAMPLE / "fixtures.yaml").read_text())
        secret["metadata"]["namespace"] = name
        (app / "secrets.yaml").write_text(self.seal(secret))
        self.release(name, release)

    def seal(self, secret: dict) -> str:
        sealed = tool(
            "kubeseal", "--cert", self.folder / CERTIFICATE, "--format", "yaml", stdin=json.dumps(secret)
        )
        assert not any(value in sealed for value in secret["stringData"].values())
        return sealed

    def switch_telemetry_on(self) -> None:
        """As docs/runbooks/telemetry.md says. Only the real key opens production's secret, so this replaces it."""
        telemetry = self.folder / "platform/cluster/telemetry"
        patches = yaml.safe_load((telemetry / "export/kustomization.yaml").read_text())["patches"]
        name = yaml.safe_load(patches[0]["patch"])[0]["value"][0]["secretRef"]["name"]
        secret = {
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": name, "namespace": "telemetry"},
            "stringData": {
                "OTLP_ENDPOINT": "http://nobody.invalid/otlp",
                "OTLP_USER": "made-up-user",
                "OTLP_TOKEN": "made-up-token",
            },
        }
        (telemetry / "export/grafana-cloud.yaml").write_text(self.seal(secret))
        file = telemetry / "kustomization.yaml"
        file.write_text(yaml.safe_dump({**yaml.safe_load(file.read_text()), "components": ["export"]}))

    def metrics(self, namespace: str, app: str, port: int) -> str:
        """What the telemetry gateway reads from a pod. Asked from its namespace, because network policies decide."""
        [pod] = self.get("-n", namespace, "pods", "-l", f"app.kubernetes.io/name={app}")["items"]
        kubectl, reader = self.harness.kubectl, ("-n", "telemetry")
        if not kubectl(*reader, "get", "pod", "reader", "--ignore-not-found", "-o", "name"):
            kubectl(*reader, "run", "reader", "--image", CURL_IMAGE, "--command", "--", "sleep", "infinity")
        kubectl(*reader, "wait", "--for=condition=Ready", "pod/reader", "--timeout=120s")
        return kubectl(
            *(
                *reader,
                "exec",
                "reader",
                "--",
                "curl",
                "--silent",
                "--show-error",
                "--fail",
                "--max-time",
                "60",
            ),
            # A network policy lets a new pod through a moment after it starts.
            *("--connect-timeout", "2", "--retry", "20", "--retry-delay", "1", "--retry-all-errors"),
            f"http://{pod['status']['podIP']}:{port}/metrics",
        )

    def release(self, name: str, release: dict) -> None:
        file = self.folder / "delivery/apps" / name / "release.yaml"
        file.write_text(yaml.safe_dump({**release, "platform": TEST_PLATFORM}))

    def visitors(self, name: str, path: str = "/") -> Visitors:
        return Visitors(self.harness.port(443), f"{name}.example.com", path)

    def explain(self) -> str:
        """What Argo CD says, for when a test gives up."""
        lines = []
        for item in self.get("-n", "argocd", "applications")["items"]:
            status = item.get("status", {})
            behind = [r for r in status.get("resources", []) if r.get("status") != "Synced"]
            state = [status.get(part, {}).get("status") for part in ("sync", "health")]
            said = [status.get("conditions"), status.get("operationState", {}).get("message"), behind]
            lines.append(f"{item['metadata']['name']}: {state} {said}")
        return "\n".join(lines)


@pytest.fixture(scope="module")
def images(empty_cluster):
    sample = {version: (version, fault) for version, fault in (("v1", ""), ("v2", ""), ("broken", "errors"))}
    return {
        name: empty_cluster.build(SAMPLE, version, fault=fault) for name, (version, fault) in sample.items()
    }


@pytest.fixture(scope="module")
def factory(empty_cluster, images, tmp_path_factory):
    """The cluster after a rebuild: two applications run v1, and nothing was applied by hand but the bootstrap."""
    factory = Factory(empty_cluster, tmp_path_factory.mktemp("factory"))
    factory.bootstrap("new-key", "--replace")  # Production's certificate may be there.
    factory.switch_telemetry_on()
    for name in ("good", "bad"):
        factory.add_app(name, images["v1"])
    factory.promote(factory.merge("Everything that production needs"))
    try:
        assert "Nothing was written" in factory.bootstrap("install").stdout
        assert not empty_cluster.kubectl("get", "namespace", "argocd", "--ignore-not-found")
        factory.bootstrap("install", "--apply")
        yield factory
    finally:
        if empty_cluster.kubectl("get", "namespace", "argocd", "--ignore-not-found", check=False):
            print(factory.explain())
        factory.server.shutdown()


def test_an_empty_cluster_becomes_production_from_git_alone(factory):
    names = {item["metadata"]["name"] for item in factory.get("-n", "argocd", "applications")["items"]}
    assert names == {
        *("production", "platform-argo-cd", "platform-argo-rollouts", "platform-sealed-secrets"),
        *("platform-policies", "platform-telemetry", "good", "bad"),
    }
    for name in ("good", "bad"):
        # The ingress controller answers 503 until it notices the pods, a moment after they are ready.
        def first_page(name=name):
            answer = factory.visitors(name).request()
            return answer.status == 200 and answer

        assert wait_for("the first page", first_page, 30).getheader("X-Version") == "v1"
    # The page greets with a value that Git holds only sealed.
    secret = factory.get("-n", "good", "secret", "sample-env")
    assert sorted(secret["data"]) == ["GREETING", "UPSTREAM"]


def test_the_cluster_keeps_no_state(factory):
    assert factory.get("persistentvolumeclaims", "--all-namespaces")["items"] == []


@pytest.mark.parametrize(
    "edit, look, expected",
    [
        (
            ("-n", "good", "scale", "rollout", "web", "--replicas=1"),
            ("-n", "good", "rollout", "web", "-o", "jsonpath={.spec.replicas}"),
            "2",
        ),
        (
            ("-n", "good", "delete", "service", "room"),
            ("-n", "good", "service", "room", "-o", "jsonpath={.spec.type}"),
            "ClusterIP",
        ),
        (
            ("delete", "validatingadmissionpolicybinding", "stateless"),
            ("validatingadmissionpolicybinding", "stateless", "-o", "jsonpath={.spec.policyName}"),
            "stateless",
        ),
        (
            (
                "-n",
                "argocd",
                "patch",
                "appproject",
                "apps",
                "--type=merge",
                "-p",
                '{"spec":{"description":"mine"}}',
            ),
            ("-n", "argocd", "appproject", "apps", "-o", "jsonpath={.spec.description}"),
            "Applications. They get what the web-service chart makes, in a namespace of their own.",
        ),
    ],
    ids=["app, changed", "app, deleted", "platform, deleted", "Argo CD's own rules"],
)
def test_a_manual_edit_is_reverted_by_itself(factory, edit, look, expected):
    now = lambda: factory.harness.kubectl("get", *look, check=False)
    assert now() == expected
    factory.harness.kubectl(*edit)
    started = time.monotonic()
    wait_for("the edit to be reverted", lambda: now() == expected, REVERTED_WITHIN, every=0.5)
    print(f"reverted after {time.monotonic() - started:.1f} s")


@pytest.fixture(scope="module")
def releases(factory, images):
    """Merge a good and a broken version, see that nothing happens, then promote both and watch."""
    factory.release("good", images["v2"])
    factory.release("bad", images["broken"])
    merged = factory.merge("Release v2 of both")
    before = {
        name: factory.harness.rollout(name, "web")["metadata"]["generation"] for name in ("good", "bad")
    }
    factory.look_now()
    time.sleep(15)
    after = {name: factory.harness.rollout(name, "web")["metadata"]["generation"] for name in ("good", "bad")}

    visitors = {
        (name, path): factory.visitors(name, path) for name in ("good", "bad") for path in ("/", "/room")
    }
    shares = []
    for each in visitors.values():
        each.__enter__()
    try:
        factory.promote(merged)
        factory.look_now()

        def look_at_share():
            weighted = factory.get("-n", "good", "traefikservice", "web")["spec"]["weighted"]["services"]
            shares.append(next(s["weight"] for s in weighted if s["name"] == "web-canary"))

        def finished():
            # Look again all the time, so that self-healing has every chance to undo a canary.
            factory.look_now()
            factory.harness.kubectl(
                *("-n", "argocd", "annotate", "application", "good", "--overwrite"),
                "argocd.argoproj.io/refresh=hard",
            )
            look_at_share()
            phases = {}
            for name, component in itertools.product(("good", "bad"), ("web", "room")):
                rollout = factory.harness.rollout(name, component)
                image = rollout["spec"]["template"]["spec"]["containers"][0]["image"]
                wanted = images["v2" if name == "good" else "broken"]["components"][component]["image"][
                    "digest"
                ]
                seen = rollout["status"].get("observedGeneration") == str(rollout["metadata"]["generation"])
                phase = rollout["status"].get("phase")
                if not (image.endswith(wanted) and seen and phase in ("Healthy", "Degraded")):
                    return None
                phases[name, component] = phase
            return phases

        phases = wait_for("both releases to settle", finished, 300)
        time.sleep(6)  # What visitors get now is where they stay.
        # The share goes back to zero just before the release settles, so the last look above can be too early.
        look_at_share()
    finally:
        for each in visitors.values():
            each.__exit__()
    return {"before": before, "after": after, "phases": phases, "visitors": visitors, "shares": shares}


def test_a_merge_changes_nothing_until_it_is_promoted(releases):
    assert releases["before"] == releases["after"]


def test_a_good_version_is_released_in_steps_that_argo_cd_leaves_alone(releases):
    assert releases["phases"]["good", "web"] == releases["phases"]["good", "room"] == "Healthy"
    steps = [share for share, _ in itertools.groupby(releases["shares"])]
    assert steps in ([0, 20, 50, 0], [0, 20, 50, 100, 0])
    for path in ("/", "/room"):
        visitors = releases["visitors"]["good", path]
        assert visitors.errors == [], visitors.summary()
        assert {visit[2] for visit in visitors.all[-20:]} == {"v2"}


def test_a_broken_version_never_reaches_a_visitor(releases):
    """With a server-side apply, the blue-green component fails this: it goes live unchecked."""
    assert releases["phases"]["bad", "web"] == releases["phases"]["bad", "room"] == "Degraded"
    for path in ("/", "/room"):
        visitors = releases["visitors"]["bad", path]
        assert visitors.errors == [], visitors.summary()
        assert visitors.versions() == {"v1"}


def test_argo_cd_keeps_the_version_that_argo_rollouts_puts_in_a_selector(factory, releases):
    for service in ("room", "room-preview", "web", "web-canary"):
        selector = factory.get("-n", "good", "service", service)["spec"]["selector"]
        assert "rollouts-pod-template-hash" in selector


def test_argo_reports_what_the_alerts_ask_for(factory, releases):
    """The alerts ReleaseWithdrawn and OutOfStepWithGit select these labels. The other alerts: tests/telemetry."""
    rollouts = factory.metrics("argo-rollouts", "argo-rollouts", 8090).splitlines()
    rules = (REPOSITORY / "platform/monitoring/rules.yaml").read_text()
    withdrawn = re.compile(f'phase="({re.search(r"rollout_info.phase=~.([^\"]+)", rules)[1]})".* 1$')
    for name, expected in (("good", False), ("bad", True)):
        for component in ("web", "room"):
            start = f'rollout_info{{name="{component}",namespace="{name}"'
            [line] = [line for line in rollouts if line.startswith(start)]
            assert bool(withdrawn.search(line)) == expected, line
    applications = factory.metrics("argocd", "argocd-application-controller", 8082).splitlines()
    [policies] = [
        line
        for line in applications
        if line.startswith("argocd_app_info{") and 'name="platform-policies"' in line
    ]
    for label in ('sync_status="Synced"', 'health_status="Healthy"', 'project="platform"'):
        assert label in policies


def test_reverting_the_release_in_git_makes_it_healthy(factory, releases, images):
    factory.release("bad", images["v1"])
    factory.promote(factory.merge("Revert the broken version"))
    factory.look_now()

    def healthy():
        phases = {
            factory.harness.rollout("bad", component)["status"].get("phase") for component in ("web", "room")
        }
        return phases == {"Healthy"}

    wait_for("the revert", healthy, 120)


def test_a_version_whose_needs_are_missing_never_starts(factory, releases, images):
    """An address that only works at home, for example. Everything else about the version is fine."""
    secrets = factory.folder / "delivery/apps/good/secrets.yaml"
    right = secrets.read_text()
    secret = yaml.safe_load((SAMPLE / "fixtures.yaml").read_text())
    secret["metadata"]["namespace"] = "good"
    secret["stringData"]["UPSTREAM"] = "http://printer.invalid"
    secrets.write_text(factory.seal(secret))
    factory.release("good", images["v1"])
    before = factory.harness.rollout("good", "web")["metadata"]["generation"]
    factory.promote(factory.merge("Release with an address that the cluster cannot find"))
    factory.look_now()

    def refused():
        # Argo CD replaces the job at every attempt, so for a moment there is none.
        kubectl = factory.harness.kubectl
        failed = kubectl("-n", "good", "get", "job", "needs", "-o", "jsonpath={.status.failed}", check=False)
        return failed and kubectl("-n", "good", "logs", "job/needs", check=False)

    said = wait_for("the check to refuse it", refused, 180)
    assert "web UPSTREAM: the cluster cannot find this name" in said
    time.sleep(10)
    assert factory.harness.rollout("good", "web")["metadata"]["generation"] == before
    assert factory.visitors("good").request().getheader("X-Version") == "v2"

    secrets.write_text(right)
    factory.promote(factory.merge("Correct the address"))
    factory.look_now()
    wanted = images["v1"]["components"]["web"]["image"]["digest"]

    def released():
        rollout = factory.harness.rollout("good", "web")
        image = rollout["spec"]["template"]["spec"]["containers"][0]["image"]
        return image.endswith(wanted) and factory.harness.wait_settled("good", "web") == "Healthy"

    # Argo CD first uses up the retries of the promotion that failed.
    wait_for("the corrected release", released, 480)


def test_a_lost_sealing_key_comes_back_from_its_copy(factory, releases):
    kubectl = factory.harness.kubectl
    kubectl("-n", "kube-system", "delete", "secret", "-l", "sealedsecrets.bitnami.com/sealed-secrets-key")
    # The running controller still has the key in memory, and would put a deleted secret back at once.
    kubectl("-n", "kube-system", "rollout", "restart", "deploy/sealed-secrets-controller")
    kubectl("-n", "kube-system", "rollout", "status", "deploy/sealed-secrets-controller", "--timeout=180s")
    kubectl("-n", "good", "delete", "secret", "sample-env")
    look = ("-n", "good", "secret", "sample-env", "--ignore-not-found", "-o", "name")
    time.sleep(10)
    assert not kubectl("get", *look), (
        "the secret must stay sealed without the key, or this test shows nothing"
    )

    factory.bootstrap("restore-key")
    wait_for("the secret to be unsealed again", lambda: kubectl("get", *look), 120)
