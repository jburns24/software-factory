"""The checks before and after a release, against applications and a web server made for the test."""

import http.server
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surroundings
from surroundings import App, apps, images, page, public_needs, secrets, watch, way_in

APPS = Path(__file__).parents[2] / "delivery/apps"
IMAGE = {"repository": "ghcr.io/example/shop", "digest": "sha256:" + "0" * 64, "version": "v1"}


@pytest.fixture
def site():
    """Answers with the status in the path. A redirect leads to the page in the query."""

    class Answer(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path, _, target = self.path.partition("?")
            self.send_response(int(path.strip("/")))
            if target:
                self.send_header("Location", self.path if target == "self" else target)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def make(folder: Path, component: dict, **files) -> App:
    app = folder / "shop"
    app.mkdir()
    files = {
        "values": {"components": {"web": component}},
        "release": {"components": {"web": {"image": IMAGE}}},
        **files,
    }
    for name, content in files.items():
        (app / f"{name}.yaml").write_text(yaml.safe_dump(content))
    return App(app)


@pytest.mark.parametrize(
    "path, before, after",
    [
        ("/200", None, None),
        ("/404", None, "answers 404"),  # The ingress controller, before the application is there.
        ("/503", None, "answers 503"),
        ("/502", "Origin Server Name", "Origin Server Name"),
        ("/530", "no route", "no route"),
        ("/302?/login", None, None),
        ("/301?self", None, "redirects to itself"),
    ],
)
def test_an_address_is_judged_by_who_answers(site, path, before, after):
    for found, expected in ((way_in(site + path), before), (page(site + path), after)):
        assert (found is None) if expected is None else (expected in found), found


def test_a_name_without_an_address_needs_a_route():
    assert "Add a route" in way_in("https://shop.invalid/")


def test_pages_are_what_the_release_check_asks(tmp_path):
    component = {"route": {"host": "shop.example.com"}, "releaseCheck": {"paths": ["/", "/api?x=1"]}}
    assert make(tmp_path, component).pages() == [
        "https://shop.example.com/",
        "https://shop.example.com/api?x=1",
    ]


def test_public_needs_must_be_known_to_public_dns(tmp_path):
    env = {
        "API": "https://printer.invalid/v1",
        "CACHE": "redis://cache:6379",
        "HERE": "127.0.0.1:80",
        "KEPT": "",
    }
    needs = [{"variable": name} for name in ("API", "CACHE", "HERE")] + [{"variable": "KEPT", "secret": "s"}]
    [problem] = public_needs(make(tmp_path, {"env": env, "needs": needs}))
    assert "API" in problem and "printer.invalid" in problem


SEALED = {
    "kind": "SealedSecret",
    "metadata": {"name": "shop-env", "namespace": "shop"},
    "spec": {"encryptedData": {"KEY": "x"}},
}
INVENTED = {"kind": "Secret", "metadata": {"name": "shop-env"}, "stringData": {"KEY": "made up"}}


@pytest.mark.parametrize(
    "files, needs, complaint",
    [
        ({"secrets": SEALED, "fixtures": INVENTED}, [], None),
        ({"fixtures": INVENTED}, [], "not sealed"),
        ({"secrets": {**SEALED, "metadata": {"name": "shop-env", "namespace": "other"}}}, [], "not sealed"),
        (
            {"secrets": SEALED, "fixtures": {**INVENTED, "stringData": {"KEY": "", "NEW": ""}}},
            [],
            "lacks NEW",
        ),
        ({"secrets": SEALED}, [{"variable": "API", "secret": "shop-env"}], "lacks API"),
    ],
    ids=["complete", "forgotten", "wrong namespace", "new key", "needed key"],
)
def test_secrets_that_a_test_invented_must_be_sealed(tmp_path, files, needs, complaint):
    problems = secrets(make(tmp_path, {"secrets": ["shop-env"], "needs": needs}, **files))
    assert problems == [] if complaint is None else complaint in problems[0]


@pytest.mark.parametrize(
    "pulled, architecture, complaint",
    [(0, "arm64", None), (1, "", "without a login"), (0, "amd64", "built for amd64")],
)
def test_images_must_run_on_the_nodes(tmp_path, monkeypatch, pulled, architecture, complaint):
    def docker(command, *_):
        return SimpleNamespace(
            returncode=pulled if command == "pull" else 0, stdout=architecture, stderr="denied"
        )

    monkeypatch.setattr(surroundings, "docker", docker)
    problems = images(make(tmp_path, {}))
    assert problems == [] if complaint is None else complaint in problems[0]


def test_only_the_end_of_the_watch_counts():
    """A first release answers 404 until the cluster has it. One that breaks at the end has failed."""
    answers = iter(["404"] * 3 + [None] * 100)
    assert watch(["a"], minutes=0.002, every=0.01, steady=3, look=lambda _: next(answers)) == {}
    assert watch(["a"], minutes=0, look=lambda _: "404") == {"a": "404"}


@pytest.mark.parametrize("app", apps(APPS), ids=lambda app: app.name)
def test_every_released_application_has_its_secrets(app):
    assert secrets(app) == []
