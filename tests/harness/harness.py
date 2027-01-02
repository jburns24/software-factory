"""A production-like cluster on this machine, for one test run.

It runs the Kubernetes release, ingress controller, rollout controller, policies and chart of production.
See README.md in this folder.
"""

import argparse
import base64
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import yaml

REPOSITORY = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent / "tools"
MACHINE = Path(__file__).resolve().parent / "machine"
# k3d's helper image. A k3d built from source does not know its own release, so it is named here.
K3D_TOOLS_IMAGE = (
    "ghcr.io/k3d-io/k3d-tools:5.9.0@sha256:c57abce697e66feeb826922718738fe186b47779312d49d4e51e6fb9b8a6f34d"
)
REGISTRY_PORT = 5000
# For tests that ask something from inside the cluster.
TELEMETRY_HOST = "gateway.telemetry"  # As in the chart's platform.otlpEndpoint.
CURL_IMAGE = "curlimages/curl@sha256:7e4453d5b75226300a567e6b7b865d8c0da503d1550bbf5cd57849d69c8d9d4c"

DNS_LOG = """
apiVersion: v1
kind: ConfigMap
metadata: { name: coredns-custom, namespace: kube-system }
data: { log.override: log }
"""

# What differs from production, and nothing else.
TEST_PLATFORM = {
    "environment": "test",
    "blueGreenKeepSeconds": 30,
    "progressDeadlineSeconds": 45,
    "releaseCheck": {"seconds": 15},
}


def run(*command, stdin=None, check=True, quiet=False, env=None, cwd=None) -> str:
    """Run a command and return its output. On failure, show what it said."""
    result = subprocess.run(
        [str(part) for part in command],
        check=False,
        input=stdin,
        text=True,
        capture_output=True,
        env={**os.environ, **(env or {})},
        cwd=cwd,
    )
    if check and result.returncode:
        if not quiet:
            print(result.stdout[-4000:], result.stderr[-4000:], file=sys.stderr)
        raise subprocess.CalledProcessError(result.returncode, command, result.stdout, result.stderr)
    return result.stdout


def tool(name: str, *args, **options) -> str:
    """Run a tool from tools/go.mod. It runs in that folder, so pass absolute paths."""
    return run("go", "tool", name, *args, cwd=TOOLS, **options)


def export(repository: Path, commit: str, target: Path) -> Path:
    """Write the files of one commit to target, without any history."""
    archive = subprocess.run(["git", "-C", repository, "archive", commit], check=True, capture_output=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as files:
        files.extractall(target, filter="data")
    return target


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_for(what: str, condition, seconds: float, every: float = 1):
    """Return the first true result of condition, or fail after some seconds."""
    deadline = time.monotonic() + seconds
    while True:
        if result := condition():
            return result
        if time.monotonic() > deadline:
            raise TimeoutError(f"gave up after {seconds:.0f} s waiting for {what}")
        time.sleep(every)


class NotReleased(Exception):
    """Something that the application needs is missing, so the new version never started."""


def asked_names(log: str, addresses: set[str]) -> set[str]:
    """The names that these pods looked up, from the log of the cluster's DNS."""
    lookups = re.findall(r'\[INFO\] (\S+):\d+ - \d+ "(?:A|AAAA) IN (\S+)\. ', log)
    return {name.lower() for address, name in lookups if address.strip("[]") in addresses}


def undeclared_names(asked: set[str], declared: set[str], suffixes: list[str]) -> list[str]:
    """What was asked and not declared. A lookup of one short name also asks for it with every suffix of the cluster."""
    suffixes = sorted((f".{suffix}" for suffix in suffixes), key=len, reverse=True)
    expected = {name.lower() + suffix for name in declared for suffix in ("", *suffixes)}
    names = set()
    for name in asked - expected:
        suffix = next((suffix for suffix in suffixes if name.endswith(suffix)), "")
        # "name.namespace" and "name.namespace.svc" are the same Service.
        names.add(name.removesuffix(suffix).removesuffix(".svc"))
    return sorted(names)


class Harness:
    def __init__(self, name: str = "factory", platform: Path = REPOSITORY):
        self.name = name
        self.platform = platform / "platform"
        self.server = f"k3d-{name}-server-0"
        self.registry = f"{name}-registry"

    # The cluster

    def exists(self) -> bool:
        return self.server in run("docker", "ps", "--format", "{{.Names}}").split()

    def create(self, image: str | None = None) -> None:
        """Start two nodes, as production has, and install what applications need, without Argo CD."""
        self.start(image)
        self.install_platform()

    def start(self, image: str | None = None) -> None:
        """Start two empty nodes."""
        if not self.exists():
            image = (
                image or yaml.safe_load((self.platform / "cluster/k3s/version.yaml").read_text())["testImage"]
            )
            extra = self._local_settings()
            tool(
                *("k3d", "cluster", "create", self.name, "--image", image, "--agents", 1, "--no-lb"),
                *("--port", f"127.0.0.1:{free_port()}:443@server:0:direct"),
                *("--port", f"127.0.0.1:{free_port()}:80@server:0:direct"),
                *("--registry-create", f"{self.registry}:127.0.0.1:{free_port()}"),
                *("--kubeconfig-update-default=false", "--wait", "--timeout", "120s"),
                *extra,
                env={"K3D_IMAGE_TOOLS": os.environ.get("K3D_IMAGE_TOOLS", K3D_TOOLS_IMAGE)},
            )

    def _local_settings(self) -> list[str]:
        """Adapt to the machine, mostly to a Claude cloud session. None of it changes how applications run."""
        settings = []

        def mount(file: str, target: str) -> None:
            settings.extend(["--volume", f"{MACHINE / file}:/var/lib/rancher/k3s/agent/etc/{target}@all"])

        if not Path("/sys/fs/cgroup/cgroup.controllers").exists():
            mount("kubelet-cgroup-v1.conf", "kubelet.conf.d/90-cgroup-v1.conf")
        if not self._may_lower_oom_score():
            mount("containerd-oom-score.toml", "containerd/config-v3.toml.d/oom-score.toml")
        if proxy := os.environ.get("HARNESS_NODE_PROXY"):
            # For pulling images, on a machine whose only way out is a proxy.
            settings += ["--env", f"CONTAINERD_HTTPS_PROXY={proxy}@all"]
            settings += ["--env", f"CONTAINERD_NO_PROXY={self.registry}@all"]
            if bundle := os.environ.get("SSL_CERT_FILE"):
                settings += ["--volume", f"{Path(bundle).resolve()}:/etc/ssl/certs/ca-certificates.crt@all"]
        return settings

    @staticmethod
    def _may_lower_oom_score() -> bool:
        """Whether Docker can grant CAP_SYS_RESOURCE (bit 24). It can grant only what this machine has."""
        status = Path("/proc/1/status")
        if not status.exists():
            return True  # Not Linux: Docker runs in a virtual machine of its own.
        return bool(int(re.search(r"CapBnd:\s*(\w+)", status.read_text())[1], 16) >> 24 & 1)

    def delete(self) -> None:
        tool("k3d", "cluster", "delete", self.name)

    def kubectl(self, *args, **options) -> str:
        """The kubectl inside the server, which always matches the cluster's version."""
        return run("docker", "exec", "-i", self.server, "kubectl", *args, **options)

    def kubectl_command(self, folder: Path) -> Path:
        """Write a kubectl for scripts that run on this machine. It copies the folders it is given to the server."""
        command = folder / "kubectl"
        command.write_text(
            "#!/bin/sh\n"
            'for argument; do if [ -d "$argument" ]; then\n'
            f'  docker exec {self.server} rm -rf "$argument" && '
            f'docker exec {self.server} mkdir -p "$argument" && '
            f'docker cp --quiet "$argument/." "{self.server}:$argument" || exit\n'
            "fi; done\n"
            f'exec docker exec -i {self.server} kubectl "$@"\n'
        )
        command.chmod(0o755)
        return command

    def apply(self, manifests: str, *args, **options) -> str:
        """Apply as Argo CD does (tests/bootstrap has the real one). Strict validation also rejects fields that do not exist.

        Not server-side: that replaces a Service's whole selector, including the version that Argo Rollouts
        added to it, and visitors would reach the old and the new version at random.
        """
        return self.kubectl("apply", "--validate=strict", "-f", "-", *args, stdin=manifests, **options)

    def install_platform(self) -> None:
        for folder in ("cluster/argo-rollouts", "policies"):
            run("docker", "exec", self.server, "rm", "-rf", "/tmp/kustomize")
            run("docker", "cp", self.platform / folder, f"{self.server}:/tmp/kustomize")
            # Server-side, because Argo Rollouts' resource definitions are too large for the other way.
            self.kubectl("apply", "--server-side", "--kustomize", "/tmp/kustomize")
        # Log every lookup, so that undeclared() can tell what an application asked for. CoreDNS reads this when it starts.
        self.apply(DNS_LOG)
        self.kubectl("-n", "kube-system", "rollout", "restart", "deploy/coredns")
        self.kubectl("-n", "kube-system", "rollout", "status", "deploy/coredns", "--timeout=120s")
        self.kubectl("-n", "argo-rollouts", "rollout", "status", "deploy/argo-rollouts", "--timeout=180s")
        wait_for("Traefik's resource types", self._traefik_ready, 180)
        self.kubectl("-n", "kube-system", "rollout", "status", "deploy/traefik", "--timeout=120s")

    def _traefik_ready(self) -> bool:
        types = ["ingressroutes", "middlewares", "traefikservices"]
        names = self.kubectl("get", "crd", "-o", "name", check=False)
        deployed = self.kubectl("-n", "kube-system", "get", "deploy", "traefik", "-o", "name", check=False)
        return bool(deployed) and all(f"/{name}.traefik.io" in names for name in types)

    def port(self, inside: int) -> int:
        """The port on this machine that leads to a port of the ingress controller."""
        return int(run("docker", "port", self.server, f"{inside}/tcp").splitlines()[0].rsplit(":", 1)[1])

    # Applications

    def build(self, app: Path, version: str, source: Path | None = None, **build_args) -> dict:
        """Build an application's images and push them. Returns what release.yaml holds in production."""
        definition = yaml.safe_load((app / "app.yaml").read_text())
        source = source or app / definition["source"]
        port = run("docker", "port", self.registry, f"{REGISTRY_PORT}/tcp").splitlines()[0].rsplit(":", 1)[1]
        release, built = {}, {}
        for component, build in definition["components"].items():
            context = (source / build["context"]).resolve()
            dockerfile = context / build.get("dockerfile", "Dockerfile")
            # Components that share a build share its image.
            if (context, dockerfile) not in built:
                repository = f"{definition['name']}-{component}"
                local = f"localhost:{port}/{repository}:{version.lower()}"
                arguments = {"VERSION": version, **{key.upper(): value for key, value in build_args.items()}}
                flags = [part for item in arguments.items() for part in ("--build-arg", "=".join(item))]
                run("docker", "build", "--quiet", "--tag", local, "--file", dockerfile, *flags, context)
                digest = re.search(r"digest: (sha256:[0-9a-f]{64})", run("docker", "push", local))[1]
                built[context, dockerfile] = (repository, digest)
            repository, digest = built[context, dockerfile]
            image = {"repository": f"{self.registry}:{REGISTRY_PORT}/{repository}", "digest": digest}
            release[component] = {"image": {**image, "version": version}}
        return {"components": release}

    def render(self, app: Path, release: dict, *args) -> str:
        """The manifests of an application, exactly as production gets them, with the test settings."""
        name = yaml.safe_load((app / "app.yaml").read_text())["name"]
        with tempfile.TemporaryDirectory() as folder:
            overlay = Path(folder) / "overlay.yaml"
            overlay.write_text(yaml.safe_dump({**release, "platform": TEST_PLATFORM}))
            return tool(
                *("helm", "template", name, self.platform / "charts/web-service", "--namespace", name),
                *("--values", app / "values.yaml", "--values", overlay, *args),
            )

    def deploy(self, app: Path, release: dict) -> str:
        """Apply a release as Argo CD does, and return when it has started. Returns the namespace.

        Raises NotReleased if something that the application needs is missing.
        """
        name = yaml.safe_load((app / "app.yaml").read_text())["name"]
        if (app / "fixtures.yaml").exists():
            self.apply(self.render(app, release, "--show-only", "templates/namespace.yaml"))
            self.apply((app / "fixtures.yaml").read_text(), "--namespace", name)
        self._apply_in_waves(name, self.render(app, release))
        return name

    def _apply_in_waves(self, namespace: str, manifests: str) -> None:
        """What Argo CD does with sync waves and hooks: a job that fails keeps everything after it from being applied."""
        waves = {}
        for manifest in filter(None, yaml.safe_load_all(manifests)):
            notes = manifest["metadata"].get("annotations", {})
            waves.setdefault(int(notes.get("argocd.argoproj.io/sync-wave", 0)), []).append(manifest)
        for _, wave in sorted(waves.items()):
            jobs = [manifest["metadata"]["name"] for manifest in wave if manifest["kind"] == "Job"]
            for job in jobs:
                self.kubectl("-n", namespace, "delete", "job", job, "--ignore-not-found", "--wait")
            self.apply(yaml.safe_dump_all(wave))
            for job in jobs:
                self._wait_for_job(namespace, job)

    def _wait_for_job(self, namespace: str, job: str) -> None:
        def finished():
            status = json.loads(self.kubectl("-n", namespace, "get", "job", job, "-o", "json"))["status"]
            return {c["type"] for c in status.get("conditions", []) if c["status"] == "True"} & {
                "Complete",
                "Failed",
            }

        if "Failed" in wait_for(f"the job {namespace}/{job}", finished, 300):
            raise NotReleased(self.kubectl("-n", namespace, "logs", f"job/{job}", "--tail=50", check=False))

    def undeclared(self, app: Path) -> list[str]:
        """The names that the running application looked up, and that no component lists in its needs."""
        name = yaml.safe_load((app / "app.yaml").read_text())["name"]
        components = yaml.safe_load((app / "values.yaml").read_text())["components"]
        # Its own components and the platform's collectors are always there.
        declared = {"localhost", TELEMETRY_HOST, *components}
        for component in components.values():
            for need in component.get("needs", []):
                value = component.get("env", {}).get(need["variable"]) or self._secret(name, need)
                declared.add(urlsplit(value if "://" in value else f"//{value}").hostname or "")
        pods = json.loads(
            self.kubectl("-n", name, "get", "pods", "-l", f"app.kubernetes.io/part-of={name}", "-o", "json")
        )
        addresses = {ip["ip"] for pod in pods["items"] for ip in pod["status"].get("podIPs", [])}
        log = self.kubectl("-n", "kube-system", "logs", "-l", "k8s-app=kube-dns", "--tail=-1")
        # Pods also try the search domains of the machine that runs the cluster.
        resolver = run("docker", "exec", self.server, "cat", "/etc/resolv.conf")
        search = [
            domain for line in re.findall(r"^search (.+)$", resolver, re.MULTILINE) for domain in line.split()
        ]
        suffixes = [f"{name}.svc.cluster.local", "svc.cluster.local", "cluster.local", *search]
        return undeclared_names(asked_names(log, addresses), declared, suffixes)

    def _secret(self, namespace: str, need: dict) -> str:
        secret = json.loads(self.kubectl("-n", namespace, "get", "secret", need["secret"], "-o", "json"))
        return base64.b64decode(secret["data"][need["variable"]]).decode().strip()

    def rollout(self, namespace: str, component: str) -> dict:
        return json.loads(self.kubectl("-n", namespace, "get", "rollout", component, "-o", "json"))

    def wait_settled(self, namespace: str, component: str, seconds: float = 180) -> str:
        """Wait until the latest release is Healthy or Degraded, and say which."""

        def settled():
            rollout = self.rollout(namespace, component)
            status = rollout.get("status", {})
            seen = status.get("observedGeneration") == str(rollout["metadata"]["generation"])
            return seen and status.get("phase") in ("Healthy", "Degraded") and status["phase"]

        return wait_for(f"{namespace}/{component} to settle", settled, seconds)


def released(app: Path) -> dict | None:
    path = app / "release.yaml"
    return yaml.safe_load(path.read_text()) if path.exists() else None


def addresses(harness: Harness, app: Path) -> list[tuple[str, int]]:
    """Each host name of an application, and the port on this machine that answers for it."""
    components = yaml.safe_load((app / "values.yaml").read_text())["components"]
    hosts = sorted({c["route"]["host"] for c in components.values() if "route" in c})
    return [(host, harness.port(443)) for host in hosts]


def wait_for_route(host: str, port: int, seconds: float = 20) -> None:
    """Give the ingress controller a moment to learn about a new application.

    A release is Healthy when its pods are. The ingress controller notices a few seconds later, and answers 404 or 503
    until then. An application may mean such an answer, so this stops waiting without an error.
    """
    url = f"https://{host}:{port}/"
    options = ["--insecure", "--noproxy", host, "--resolve", f"{host}:{port}:127.0.0.1", "--max-time", "5"]
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        status = run(
            "curl",
            "--silent",
            "--output",
            "/dev/null",
            "--write-out",
            "%{http_code}",
            *options,
            url,
            check=False,
        )
        if status not in ("000", "404", "502", "503"):
            return
        time.sleep(1)


def up(options) -> int:
    with tempfile.TemporaryDirectory() as folder:
        platform = export(REPOSITORY, options.ref, Path(folder) / "platform") if options.ref else REPOSITORY
        app = options.app.resolve()
        if options.ref and app.is_relative_to(REPOSITORY):
            app = platform / app.relative_to(REPOSITORY)
        source = options.source.resolve() if options.source else None
        version = options.version or "local"
        if options.source_ref:
            repository = source or REPOSITORY
            commit = run(
                "git", "-C", repository, "rev-parse", "--short=12", f"{options.source_ref}^{{commit}}"
            ).strip()
            exported = export(repository, commit, Path(folder) / "source")
            # Without --source the code is part of this repository, at the place that app.yaml names.
            code = yaml.safe_load((app / "app.yaml").read_text()).get("source", ".")
            source = exported if source else exported / options.app.resolve().relative_to(REPOSITORY) / code
            version = options.version or commit

        harness = Harness(options.name, platform)
        harness.create(options.k3s)
        release = None if source else released(app)
        try:
            namespace = harness.deploy(app, release or harness.build(app, version, source))
        except NotReleased as error:
            print(f"Not released, because something it needs is missing:\n{error}", file=sys.stderr)
            return 1
        components = yaml.safe_load((app / "values.yaml").read_text())["components"]
        # Long enough for a slow start at every step of a release strategy.
        phases = {name: harness.wait_settled(namespace, name, 480) for name in components}
        for name, phase in phases.items():
            print(f"{namespace}/{name}: {phase}")
        for host, port in addresses(harness, app):
            wait_for_route(host, port)
            print(
                f"curl --insecure --noproxy {host} --resolve {host}:{port}:127.0.0.1 https://{host}:{port}/"
            )
        return 0 if set(phases.values()) == {"Healthy"} else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--name", default="factory", help="cluster name, so that several can run side by side"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("up", help="start the cluster if needed, then release an application to it")
    start.add_argument("app", type=Path, help="folder with app.yaml and values.yaml")
    start.add_argument("--ref", help="commit of this repository to take the platform and the app folder from")
    start.add_argument(
        "--source", type=Path, help="checkout of the application to build, instead of release.yaml"
    )
    start.add_argument("--source-ref", help="commit of the application to build")
    start.add_argument(
        "--version",
        help="name of this version. A new name is a release, even of the same code",
    )
    start.add_argument("--k3s", help="k3s image, to try another Kubernetes release")
    address = commands.add_parser("address", help="print the host name and port that reach an application")
    address.add_argument("app", type=Path, help="folder with values.yaml")
    needs = commands.add_parser(
        "needs", help="fail if the running application looked up a name that it does not declare"
    )
    needs.add_argument("app", type=Path, help="folder with app.yaml and values.yaml")
    kubectl = commands.add_parser("kubectl", help="run kubectl in the cluster")
    kubectl.add_argument("args", nargs=argparse.REMAINDER)
    commands.add_parser("down", help="delete the cluster and everything in it")
    options = parser.parse_args()

    missing = [name for name in ("docker", "go", "git") if not shutil.which(name)]
    if missing:
        parser.error(f"install first: {', '.join(missing)}")
    if options.command == "up":
        return up(options)
    if options.command == "address":
        for host, port in addresses(Harness(options.name), options.app):
            print(host, port)
        return 0
    if options.command == "needs":
        names = Harness(options.name).undeclared(options.app)
        for name in names:
            print(f"The application looked up {name}, which is not in its needs.")
        if names:
            print("Add the variable that holds it to needs in values.yaml. See platform/charts/web-service.")
        return 1 if names else 0
    if options.command == "down":
        Harness(options.name).delete()
        return 0
    return subprocess.run(
        ["docker", "exec", "-i", Harness(options.name).server, "kubectl", *options.args],
        check=False,
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
