"""What the chart accepts, refuses and renders. Needs Go for Helm, but no cluster."""

import copy
import json
import subprocess

import pytest
import yaml
from conftest import SAMPLE
from harness import Harness

pytestmark = pytest.mark.golden_path

DIGEST = "sha256:" + "0" * 64
IMAGE = {"repository": "ghcr.io/example/sample", "digest": DIGEST, "version": "v1.2.3"}
RELEASE = {"components": {"web": {"image": IMAGE}, "room": {"image": IMAGE}}}


def render(changes: dict | None = None) -> dict:
    release = copy.deepcopy(RELEASE)
    release["components"]["web"].update(changes or {})
    manifests = yaml.safe_load_all(Harness().render(SAMPLE, release))
    return {(m["kind"], m["metadata"]["name"]): m for m in manifests if m}


def test_runs_the_released_digest_and_reports_its_version():
    pod = render()["Rollout", "web"]["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == f"ghcr.io/example/sample@{DIGEST}"
    env = {item["name"]: item.get("value") for item in container["env"]}
    assert "service.version=v1.2.3" in env["OTEL_RESOURCE_ATTRIBUTES"]
    assert "deployment.environment.name=test" in env["OTEL_RESOURCE_ATTRIBUTES"]


def test_the_release_check_asks_only_the_new_version():
    manifests = render({"releaseCheck": {"paths": ["/", "/a"], "maxErrorPercent": 0}})
    targets = {}
    for name in ("web", "room"):
        job = manifests["AnalysisTemplate", name]["spec"]["metrics"][0]["provider"]["job"]["spec"]
        targets[name] = {e["name"]: e["value"] for e in job["template"]["spec"]["containers"][0]["env"]}
    assert targets["web"]["TARGET"] == "http://web-canary"
    assert targets["room"]["TARGET"] == "http://room-preview"
    assert targets["web"]["PATHS"] == '["/","/a"]'
    assert targets["web"]["MAX_ERROR_PERCENT"] == "0"


def test_a_sync_during_a_release_falls_back_to_the_old_version():
    services = render()["TraefikService", "web"]["spec"]["weighted"]["services"]
    assert {service["name"]: service["weight"] for service in services} == {"web": 100, "web-canary": 0}


def test_needs_are_checked_after_the_secrets_and_before_the_new_version():
    manifests = render({"env": {"API": "https://api.example.com"}, "needs": [{"variable": "API"}]})
    job = manifests["Job", "needs"]
    waves = [
        int(manifests[key]["metadata"].get("annotations", {}).get("argocd.argoproj.io/sync-wave", 0))
        for key in (("ConfigMap", "needs"), ("Job", "needs"), ("Rollout", "web"), ("Rollout", "room"))
    ]
    assert waves == [0, 1, 2, 2]
    env = {item["name"]: item for item in job["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["NEED_0"]["value"] == "https://api.example.com"
    assert json.loads(env["NEEDS"]["value"]) == [{"component": "web", "variable": "API", "mayBeOff": False}]


def test_an_application_without_needs_gets_no_check():
    assert ("Job", "needs") not in render({"needs": []})


@pytest.mark.parametrize(
    "changes, complaint",
    [
        ({"image": {**IMAGE, "digest": "latest"}}, "digest"),
        ({"strategy": "recreate"}, "strategy"),
        ({"route": None}, "route"),
        ({"volumes": []}, "volumes"),
        ({"health": {"live": None}}, "live"),
        ({"needs": [{"variable": "MISSING"}]}, "not in its env"),
        ({"needs": [{"variable": "A", "secret": "other"}]}, "not in its secrets"),
    ],
    ids=[
        "tag",
        "unknown strategy",
        "canary without route",
        "volumes",
        "no health path",
        "unset need",
        "unknown secret",
    ],
)
def test_refuses_what_the_contract_does_not_allow(changes, complaint):
    with pytest.raises(subprocess.CalledProcessError) as error:
        render(changes)
    assert complaint in error.value.stderr
