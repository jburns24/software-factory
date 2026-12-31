#!/usr/bin/env python3
"""Set up the cluster, or rebuild it from nothing. The steps around it are in docs/runbooks/cluster.md.

It installs the sealing key with the controller that uses it, Argo CD, and the folder that Argo CD follows.
Argo CD does the rest, and from then on keeps the cluster equal to Git, itself included.
Needs kubectl, git and openssl, and nothing outside Python's standard library.
"""

import argparse
import base64
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
CERTIFICATE = "platform/cluster/sealed-secrets/sealing-cert.pem"
PRODUCTION = "delivery/production"
KEY_LABEL = "sealedsecrets.bitnami.com/sealed-secrets-key"
KUBECTL = shlex.split(os.environ.get("KUBECTL", "kubectl"))


class Refused(Exception):
    """The reason why nothing was done, in words for the person who asked."""


def run(*command, stdin: str | None = None, check: bool = True) -> str:
    result = subprocess.run(
        [str(part) for part in command], check=False, input=stdin, text=True, capture_output=True
    )
    if check and result.returncode:
        raise Refused(f"{command[0]} {command[1]} failed:\n{result.stderr.strip()[-3000:]}")
    return result.stdout


def kubectl(*args, **options) -> str:
    return run(*KUBECTL, *args, **options)


def apply(*args, **options) -> None:
    """Apply under the name that Argo CD uses, so that no field is left with a second owner."""
    kubectl(
        *("apply", "--server-side", "--force-conflicts", "--field-manager=argocd-controller", *args),
        **options,
    )


# The sealing key


def public_key_of_certificate(pem: str) -> str:
    return run("openssl", "x509", "-noout", "-pubkey", stdin=pem)


def public_key_of_private_key(pem: str) -> str:
    return run("openssl", "pkey", "-pubout", stdin=pem)


def matching_key(key_file: Path, certificate: str) -> str:
    """Read a private key, and refuse one that does not open what the certificate seals."""
    key = key_file.read_text()
    if public_key_of_private_key(key) != public_key_of_certificate(certificate):
        raise Refused(f"{key_file} is not the key for {CERTIFICATE}. Secrets in Git would stay sealed.")
    return key


def new_key(options) -> None:
    key_file, certificate = options.key.resolve(), REPOSITORY / CERTIFICATE
    if key_file.is_relative_to(REPOSITORY):
        raise Refused("Write the key outside the repository. The repository is public.")
    if key_file.exists():
        raise Refused(f"{key_file} exists already.")
    if certificate.exists() and not options.replace:
        raise Refused(f"{CERTIFICATE} exists. To replace the key, follow the runbook and add --replace.")
    os.close(os.open(key_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    # Ten years: kubeseal refuses a certificate that has expired.
    run(
        *("openssl", "req", "-x509", "-newkey", "rsa:4096", "-noenc", "-sha256", "-days", "3650"),
        *("-subj", "/CN=sealed-secrets", "-keyout", key_file, "-out", certificate),
    )
    print(
        f"Private key: {key_file}\nSave its whole content in your password manager now, then check the copy."
    )
    print(f"Certificate: {CERTIFICATE}\nIt is public. Commit it.")


def check_key(options) -> None:
    matching_key(options.key, (REPOSITORY / CERTIFICATE).read_text())
    print(f"This is the key for {CERTIFICATE}.")


def key_secret(key: str, certificate: str) -> str:
    fingerprint = run("openssl", "x509", "-noout", "-fingerprint", "-sha256", stdin=certificate)
    name = "sealed-secrets-key-" + fingerprint.split("=")[1].replace(":", "").lower()[:12]
    data = {"tls.crt": certificate, "tls.key": key}
    return json.dumps(
        {
            "apiVersion": "v1",
            "kind": "Secret",
            "type": "kubernetes.io/tls",
            "metadata": {"name": name, "namespace": "kube-system", "labels": {KEY_LABEL: "active"}},
            "data": {k: base64.b64encode(v.encode()).decode() for k, v in data.items()},
        }
    )


# The cluster


def production_commit() -> str:
    text = (REPOSITORY / PRODUCTION / "release.yaml").read_text()
    found = re.search(r"^  commit: ([0-9a-f]{40})$", text, re.MULTILINE)
    if not found:
        raise Refused(f"{PRODUCTION}/release.yaml names no full commit.")
    return found[1]


def at_commit(commit: str, file: str) -> str:
    return run("git", "-C", REPOSITORY, "show", f"{commit}:{file}")


def look_before(commit: str) -> None:
    """Check that this is the right cluster in the right state. Writes nothing."""
    # Untracked files count too: kustomize reads the folder, not the commit.
    if run("git", "-C", REPOSITORY, "status", "--porcelain", "--", PRODUCTION):
        raise Refused(f"{PRODUCTION} has changes that are not committed.")
    run("git", "-C", REPOSITORY, "fetch", "--quiet", "origin", "main")
    if run("git", "-C", REPOSITORY, "diff", "--name-only", "FETCH_HEAD", "--", PRODUCTION):
        raise Refused(f"{PRODUCTION} differs from main. Argo CD follows main, so start from there.")

    nodes = json.loads(kubectl("get", "nodes", "-o", "json"))["items"]
    names = ", ".join(node["metadata"]["name"] for node in nodes)
    print(f"Cluster: {kubectl('config', 'current-context').strip()}, nodes {names}\nCommit:  {commit}")
    wanted = re.search(
        r"^version: (\S+)$", at_commit(commit, "platform/cluster/k3s/version.yaml"), re.MULTILINE
    )[1]
    found = {node["status"]["nodeInfo"]["kubeletVersion"] for node in nodes}
    if found != {wanted}:
        raise Refused(f"The nodes run {', '.join(sorted(found))}. This commit was tested on {wanted}.")
    if kubectl("-n", "argocd", "get", "deploy", "argocd-server", "--ignore-not-found", "-o", "name"):
        raise Refused("The namespace argocd holds a full Argo CD that this did not install. Remove it first.")


def restore_key(key_file: Path, commit: str) -> None:
    certificate = at_commit(commit, CERTIFICATE)
    apply("-f", "-", stdin=key_secret(matching_key(key_file, certificate), certificate))
    # The controller reads its keys when it starts.
    controller = ("-n", "kube-system", "deploy/sealed-secrets-controller")
    if kubectl("get", *controller, "--ignore-not-found", "-o", "name"):
        kubectl("rollout", "restart", *controller)
        kubectl("rollout", "status", *controller, "--timeout=180s")


def install(options) -> None:
    commit = production_commit()
    look_before(commit)
    matching_key(options.key, at_commit(commit, CERTIFICATE))
    if not options.apply:
        print("Everything is in place. Nothing was written. Add --apply to install.")
        return
    restore_key(options.key, commit)
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "commit.tar"
        run("git", "-C", REPOSITORY, "archive", "-o", archive, commit, "platform/cluster")
        run("tar", "-xf", archive, "-C", folder)
        # Before any application, or its first release could run out of time while its secrets are still sealed.
        apply("-k", Path(folder) / "platform/cluster/sealed-secrets")
        kubectl(
            *("-n", "kube-system", "rollout", "status", "deploy/sealed-secrets-controller"),
            "--timeout=300s",
        )
        print("Sealed Secrets: running, with the key")
        apply("-k", Path(folder) / "platform/cluster/argo-cd")
    for kind in ("applications", "applicationsets", "appprojects"):
        kubectl("wait", "--for=condition=Established", f"crd/{kind}.argoproj.io", "--timeout=60s")
    for workload in (
        "statefulset/argocd-application-controller",
        "deploy/argocd-repo-server",
        "deploy/argocd-applicationset-controller",
    ):
        kubectl("-n", "argocd", "rollout", "status", workload, "--timeout=600s")
    print("Argo CD: running")
    apply("-k", REPOSITORY / PRODUCTION)
    wait_until_in_step(commit)


def applications() -> dict[str, tuple[str, str]]:
    items = json.loads(kubectl("-n", "argocd", "get", "applications", "-o", "json"))["items"]
    states = {}
    for item in items:
        status = item.get("status", {})
        synced = status.get("sync", {}).get("status", "Unknown")
        states[item["metadata"]["name"]] = (synced, status.get("health", {}).get("status", "Unknown"))
    return states


def expected_applications(commit: str) -> set[str]:
    """What the ApplicationSets in delivery/production make of a commit."""
    files = run("git", "-C", REPOSITORY, "ls-tree", "-r", "--name-only", commit).splitlines()
    folders = {match[1] for file in files if (match := re.match(r"platform/cluster/([^/]+)/", file))}
    apps = {
        match[1] for file in files if (match := re.fullmatch(r"delivery/apps/([^/]+)/release.yaml", file))
    }
    return {"production", "platform-policies", *(f"platform-{name}" for name in folders - {"k3s"}), *apps}


def wait_until_in_step(commit: str, seconds: int = 900) -> None:
    deadline = time.monotonic() + seconds
    expected = expected_applications(commit)
    while True:
        states = applications()
        behind = {name for name in expected if states.get(name) != ("Synced", "Healthy")}
        if not behind or time.monotonic() > deadline:
            break
        time.sleep(3)
    for name in sorted(expected | states.keys()):
        print(f"{name}: {', '.join(states.get(name, ('missing',)))}")
    if behind:
        raise Refused(f"Not in step with Git after {seconds} s: {', '.join(sorted(behind))}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(required=True)

    def command(name: str, action, text: str):
        added = commands.add_parser(name, help=text, description=text)
        added.add_argument("--key", type=Path, required=True, help="file with the private sealing key")
        added.set_defaults(action=action)
        return added

    command(
        "new-key", new_key, "Make the sealing key and its public certificate. Once, before the first install."
    ).add_argument("--replace", action="store_true", help="replace the certificate that is there")
    command("check-key", check_key, "Prove that a saved copy of the key is the right one.")
    command(
        "install", install, "Install or repair the cluster. Without --apply it only checks."
    ).add_argument("--apply", action="store_true", help="write to the cluster")
    command(
        "restore-key",
        lambda options: restore_key(options.key, production_commit()),
        "Write the sealing key to a running cluster, for a lost or a replaced key.",
    )
    options = parser.parse_args()
    try:
        options.action(options)
    except Refused as reason:
        print(reason, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
