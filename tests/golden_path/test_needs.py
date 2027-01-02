"""An application says what it needs. These tests take it away, and use things that were never declared."""

import http.server
import json
import shutil
import ssl
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml
from conftest import SAMPLE
from harness import REPOSITORY, NotReleased, free_port, run, wait_for
from visitors import Visitors

pytestmark = pytest.mark.golden_path
CHART = REPOSITORY / "platform/charts/web-service"


def deploy_changed(harness, app: Path, upstream: str, release: dict) -> str:
    secret = yaml.safe_load((SAMPLE / "fixtures.yaml").read_text())
    secret["stringData"]["UPSTREAM"] = upstream
    (app / "fixtures.yaml").write_text(yaml.safe_dump(secret))
    return harness.deploy(app, release)


def test_a_version_starts_only_when_its_needs_are_met_and_declared(harness, tmp_path):
    app = tmp_path / "needy"
    shutil.copytree(SAMPLE, app)
    for file in ("app.yaml", "values.yaml"):
        text = (app / file).read_text()
        (app / file).write_text(
            text.replace("name: sample", "name: needy").replace("sample.example", "needy.example")
        )
    values = yaml.safe_load((app / "values.yaml").read_text())
    values["components"]["web"]["needs"] = [{"variable": "UPSTREAM", "secret": "sample-env"}]
    (app / "values.yaml").write_text(yaml.safe_dump(values))
    right = yaml.safe_load((app / "fixtures.yaml").read_text())["stringData"]["UPSTREAM"]
    v1, v2 = (harness.build(app, version) for version in ("v1", "v2"))

    # Not even a first release starts, and that one has no old version to compare with.
    with pytest.raises(NotReleased, match="web UPSTREAM: the cluster cannot find this name"):
        deploy_changed(harness, app, "http://printer.invalid", v1)
    assert not harness.kubectl("-n", "needy", "get", "rollouts", "-o", "name")

    deploy_changed(harness, app, right, v1)
    assert harness.wait_settled("needy", "web") == "Healthy"
    site = Visitors(harness.port(443), "needy.example.com", "/upstream")
    wait_for("an answer through the application", lambda: site.request().status == 200, 30)
    assert harness.undeclared(app) == []

    with pytest.raises(NotReleased, match="web UPSTREAM: it was found, but"):
        deploy_changed(harness, app, right.replace("9153", "9154"), v2)
    image = harness.rollout("needy", "web")["spec"]["template"]["spec"]["containers"][0]["image"]
    assert image.endswith(v1["components"]["web"]["image"]["digest"])

    del values["components"]["web"]["needs"]
    (app / "values.yaml").write_text(yaml.safe_dump(values))
    [name] = harness.undeclared(app)
    assert name.startswith("kube-dns.kube-system")


@pytest.fixture(scope="module")
def doors(tmp_path_factory):
    """Something that answers, something with a certificate for another name, and something that is off."""
    folder = tmp_path_factory.mktemp("certificate")
    run(
        *("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=other"),
        *("-addext", "subjectAltName=DNS:other", "-keyout", folder / "key", "-out", folder / "cert"),
    )
    servers = [http.server.ThreadingHTTPServer(("", 0), http.server.BaseHTTPRequestHandler) for _ in "ab"]
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / "cert", folder / "key")
    servers[1].socket = context.wrap_socket(servers[1].socket, server_side=True)
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    yield {"open": servers[0].server_port, "secure": servers[1].server_port, "off": free_port()}
    for server in servers:
        server.shutdown()


def ask(value: str, may_be_off: bool) -> tuple[bool, str]:
    image = yaml.safe_load((CHART / "values.yaml").read_text())["platform"]["releaseCheck"]["image"]
    need = json.dumps([{"component": "web", "variable": "A", "mayBeOff": may_be_off}])
    result = subprocess.run(
        [
            *(
                "docker",
                "run",
                "--rm",
                "--add-host",
                "here:host-gateway",
                "--volume",
                f"{CHART / 'files'}:/s:ro",
            ),
            *("--env", f"NEEDS={need}", "--env", f"NEED_0={value}", image, "run", "--quiet", "/s/needs.js"),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0, result.stdout + result.stderr


CASES = [
    ("http://here:{open}/path", False, None),
    ("postgresql://user:hunter2@here:{open}/db", False, None),
    ("https://here:{secure}", True, "certificate"),
    ("http://here:{off}", False, "refuses"),
    ("http://here:{off}", True, None),
    ("http://printer.invalid", True, "cannot find this name"),
    ("here", False, "address with a port"),
]


def test_the_check_says_what_is_wrong_and_keeps_passwords_to_itself(doors):
    with ThreadPoolExecutor() as pool:
        results = list(pool.map(lambda case: ask(case[0].format(**doors), case[1]), CASES))
    for (value, _, complaint), (passed, said) in zip(CASES, results, strict=True):
        assert passed == (complaint is None), (value, said)
        assert (complaint or "web A: ") in said
        assert "hunter2" not in said
