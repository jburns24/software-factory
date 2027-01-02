#!/usr/bin/env python3
"""Checks what applications expect from outside the cluster: public addresses, images and secrets.

Runs on GitHub, without access to the cluster. What only the cluster can see is checked there, by the `needs` of the
web-service chart. See docs/runbooks/live-only-problems.md.
"""

import argparse
import http.client
import json
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import yaml

ARCHITECTURE = "arm64"  # The production nodes.
CLUSTER_NAMES = (".svc", ".svc.cluster.local")
# What Cloudflare answers itself when the way from it to the ingress controller is broken.
TUNNEL = {
    502: "the tunnel does not trust or reach the ingress controller. Set Origin Server Name of its route to this host name",
    504: "the ingress controller does not answer the tunnel in time",
    530: "the tunnel is not connected, or has no route for this host name",
    **dict.fromkeys(range(520, 528), "Cloudflare does not get an answer from the ingress controller"),
}


@dataclass
class App:
    folder: Path

    def read(self, file: str) -> dict:
        path = self.folder / file
        return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def components(self) -> dict:
        return self.read("values.yaml").get("components", {})

    @property
    def released(self) -> dict:
        return self.read("release.yaml").get("components", {})

    def pages(self) -> list[str]:
        """The addresses that the release check asks, as a visitor reaches them."""
        pages = []
        for component in self.components.values():
            if "route" in component:
                paths = component.get("releaseCheck", {}).get("paths") or component["route"].get(
                    "paths", ["/"]
                )
                pages += [f"https://{component['route']['host']}{path}" for path in paths]
        return pages


def apps(folder: Path) -> list[App]:
    return [App(file.parent) for file in sorted(folder.glob("*/values.yaml"))]


def ask(url: str) -> tuple[int, str | None] | str:
    """The status and the redirect target of one request, or what went wrong. Follows nothing."""
    parts = urlsplit(url)
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = kind(parts.hostname, parts.port, timeout=15)
    try:
        connection.request(
            "GET",
            f"{parts.path or '/'}{'?' + parts.query if parts.query else ''}",
            headers={"User-Agent": "software-factory-check"},
        )
        answer = connection.getresponse()
        return answer.status, answer.getheader("Location")
    except socket.gaierror:
        return "this name has no public address. Add a route for it to the tunnel"
    except ssl.SSLError as error:
        return f"its certificate is not accepted: {error.reason}"
    except (OSError, http.client.HTTPException) as error:
        return f"no answer: {error or type(error).__name__}"
    finally:
        connection.close()


def normal(url: str) -> tuple:
    parts = urlsplit(url)
    return (
        parts.scheme,
        parts.hostname,
        parts.port or {"https": 443, "http": 80}.get(parts.scheme),
        parts.path or "/",
        parts.query,
    )


def way_in(url: str) -> str | None:
    """What is wrong between a visitor and the ingress controller. An application that is not there yet is fine."""
    answer = ask(url)
    return answer if isinstance(answer, str) else TUNNEL.get(answer[0])


def page(url: str) -> str | None:
    """What a visitor would notice about a released page."""
    answer = ask(url)
    if isinstance(answer, str):
        return answer
    status, target = answer
    if status in TUNNEL:
        return TUNNEL[status]
    if target and 300 <= status < 400 and normal(urljoin(url, target)) == normal(url):
        return "it redirects to itself. The tunnel must use the HTTPS port of the ingress controller"
    return None if status < 400 else f"it answers {status}"


def public_needs(app: App) -> list[str]:
    """Needs whose address is not secret and that public DNS does not know. The cluster asks public DNS too."""
    problems = []
    for name, component in app.components.items():
        for need in component.get("needs", []):
            value = component.get("env", {}).get(need["variable"])
            if need.get("secret") or not value:
                continue
            host = urlsplit(value if "://" in value else f"//{value}").hostname or ""
            # A name without dots, or with the cluster's ending, is a Service.
            if "." not in host or host.endswith(CLUSTER_NAMES):
                continue
            try:
                socket.getaddrinfo(host, None)
            except socket.gaierror:
                problems.append(f"{name} needs {need['variable']}, and public DNS does not know {host}")
    return problems


def images(app: App) -> list[str]:
    """Images that the nodes could not run. They pull without a login."""
    problems = []
    for image in sorted(
        {f"{c['image']['repository']}@{c['image']['digest']}" for c in app.released.values()}
    ):
        pull = docker("pull", "--quiet", "--platform", f"linux/{ARCHITECTURE}", image)
        if pull.returncode:
            problems.append(f"{image} cannot be pulled without a login: {pull.stderr.strip()}")
            continue
        found = docker("image", "inspect", "--format", "{{.Architecture}}", image).stdout.strip()
        if found != ARCHITECTURE:
            problems.append(f"{image} is built for {found}, and the nodes are {ARCHITECTURE}")
    return problems


def docker(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=False, capture_output=True, text=True)


def secrets(app: App) -> list[str]:
    """Secrets that a test invented and that nobody sealed for production. Needs no network."""
    if not app.released:
        return []
    sealed = {}
    for document in documents(app.folder / "secrets.yaml"):
        if document.get("kind") == "SealedSecret" and document["metadata"].get("namespace") == app.name:
            sealed[document["metadata"]["name"]] = set(document["spec"].get("encryptedData", {}))
    wanted = {name: set() for component in app.components.values() for name in component.get("secrets", [])}
    for document in documents(app.folder / "fixtures.yaml"):
        if document.get("kind") == "Secret" and document["metadata"]["name"] in wanted:
            wanted[document["metadata"]["name"]] |= {
                *document.get("stringData", {}),
                *document.get("data", {}),
            }
    for component in app.components.values():
        for need in component.get("needs", []):
            if need.get("secret") in wanted:
                wanted[need["secret"]].add(need["variable"])
    problems = []
    for name, keys in sorted(wanted.items()):
        if name not in sealed:
            problems.append(f"the secret {name} is not sealed for the namespace {app.name} in secrets.yaml")
        elif missing := sorted(keys - sealed[name]):
            problems.append(f"the sealed secret {name} lacks {', '.join(missing)}")
    return problems


def documents(path: Path) -> list[dict]:
    return [d for d in yaml.safe_load_all(path.read_text()) if d] if path.exists() else []


def before(app: App) -> list[str]:
    """Everything that can be known before a release."""
    hosts = sorted({f"https://{urlsplit(url).hostname}/" for url in app.pages()})
    unreachable = [f"{host}: {wrong}" for host in hosts if (wrong := way_in(host))]
    return [*unreachable, *public_needs(app), *images(app), *secrets(app)]


def watch(pages: list[str], minutes: float, every: float = 30, steady: int = 5, look=page) -> dict[str, str]:
    """Ask every page until the time is over. Returns what was wrong in the last rounds.

    Never ends early: until the cluster has pulled the release, the old version answers, and a canary takes minutes.
    """
    deadline = time.monotonic() + minutes * 60
    rounds = []
    while True:
        rounds.append({url: wrong for url in pages if (wrong := look(url))})
        print(json.dumps(rounds[-1]) if rounds[-1] else f"all {len(pages)} pages answer", flush=True)
        if time.monotonic() >= deadline:
            return {url: wrong for found in rounds[-steady:] for url, wrong in found.items()}
        time.sleep(every)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("when", choices=["before", "after"], help="a release")
    parser.add_argument("apps", type=Path, help="folder with one folder per application")
    parser.add_argument("--minutes", type=float, default=15, help="how long to watch after a release")
    options = parser.parse_args()
    found = apps(options.apps)
    if options.when == "before":
        problems = {app.name: before(app) for app in found}
        lines = [f"{name}: {problem}" for name, each in problems.items() for problem in each]
    else:
        found = [app for app in found if app.released]
        pages = [url for app in found for url in app.pages()]
        lines = [f"{url}: {wrong}" for url, wrong in watch(pages, options.minutes).items()] if pages else []
    print(
        f"Checked {len(found)} applications: {', '.join(app.name for app in found) or 'none is set up for release yet'}"
    )
    for line in lines:
        print(f"::error::{line}")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
