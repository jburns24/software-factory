"""Unit tests run everywhere. Set MONITORING_INTEGRATION=1 to also use docker, and MONITORING_LIVE=1 to call the apps."""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import heartbeat
import incidents

PROMETHEUS = "prom/prometheus:v3.17.0@sha256:a6f2ddb4d32d78318cb4b13444db5bc15121785be19b74599ae1067a9a20761c"
RULES = [
    rule for group in yaml.safe_load((HERE / "rules.yaml").read_text())["groups"] for rule in group["rules"]
]
APPS = {
    path.parent.name: yaml.safe_load(path.read_text())
    for path in ROOT.glob("delivery/apps/*/monitoring.yaml")
}
integration = pytest.mark.skipif(not os.environ.get("MONITORING_INTEGRATION"), reason="needs docker")
live = pytest.mark.skipif(not os.environ.get("MONITORING_LIVE"), reason="calls production")


# --- declarations ---


@pytest.mark.parametrize("app", APPS)
def test_app_declares_an_https_address_and_paths(app):
    assert set(APPS[app]) == {"url", "paths"}
    assert re.fullmatch(r"https://[a-z0-9.-]+", APPS[app]["url"])
    assert APPS[app]["paths"]
    assert all(path.startswith("/") for path in APPS[app]["paths"])


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule["alert"])
def test_alert_links_a_section_that_exists(rule):
    path, anchor = rule["annotations"]["runbook"].split("#")
    headings = re.findall(r"^#+ (.+)$", (ROOT / path).read_text(), re.MULTILINE)
    assert anchor in {re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-") for h in headings}


def scheduled_workflows():
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        if "schedule" in (yaml.safe_load(path.read_text())[True] or {}):
            yield path


@pytest.mark.parametrize("path", list(scheduled_workflows()), ids=lambda path: path.stem)
def test_scheduled_workflow_is_missed_when_it_stops(path):
    assert f"heartbeat.py {path.stem}" in path.read_text(), "a scheduled workflow must end with a heartbeat"
    assert any(f'workflow="{path.stem}"' in rule["expr"] for rule in RULES), "a heartbeat needs a rule"


# --- incidents ---


def alert(name="AppDown", job="recipes"):
    return {
        "labels": {"alertname": name, "job": job, "severity": "page"},
        "annotations": {"summary": f"{job} is down", "description": "Probes fail.", "runbook": "docs/x.md"},
        "startsAt": "2026-12-31T05:00:00.000Z",
    }


def issue(key, *labels, number=7, author=incidents.BOT):
    names = [{"name": name} for name in ("incident", *labels)]
    return {"number": number, "body": f"x\n<!-- alert: {key} -->", "labels": names, "user": {"login": author}}


def steps(alerts, issues):
    return [step[:2] for step in incidents.plan(incidents.by_key(alerts), issues)]


def test_a_new_alert_opens_one_issue():
    assert steps([alert()], []) == [("open", "AppDown/recipes")]
    assert steps([alert()], [issue("AppDown/recipes")]) == []


def test_two_applications_with_the_same_problem_get_an_issue_each():
    alerts = [alert("ReleaseWithdrawn", job=None) for _ in range(2)]
    for each, namespace in zip(alerts, ("recipes", "five31"), strict=True):
        each["labels"] |= {"namespace": namespace, "name": "web"}
    assert set(incidents.by_key(alerts)) == {"ReleaseWithdrawn/recipes/web", "ReleaseWithdrawn/five31/web"}


def test_no_alert_names_a_node():
    """Issues are public."""
    assert not [rule["alert"] for rule in RULES if re.search(r"labels\.(node|pod|instance)", str(rule))]


def test_an_ended_alert_is_noted_once_and_left_open():
    assert steps([], [issue("AppDown/recipes")]) == [("recovered", 7)]
    assert steps([], [issue("AppDown/recipes", "recovered")]) == []


def test_an_alert_that_returns_reuses_its_issue():
    assert steps([alert()], [issue("AppDown/recipes", "recovered")]) == [("again", 7)]


def test_a_finished_drill_is_closed():
    assert steps([], [issue("AppDown/alert-drill")]) == [("close", 7)]


def test_issues_by_others_are_ignored():
    assert steps([], [issue("AppDown/recipes", author="somebody")]) == []
    assert steps([alert()], [issue("AppDown/recipes", author="somebody")]) == [("open", "AppDown/recipes")]
    assert steps([], [{**issue("AppDown/recipes"), "body": None}]) == []


def test_the_issue_can_be_found_again():
    title, body = incidents.issue_text("AppDown/recipes", alert())
    assert title == "recipes is down"
    assert "Firing since 2026-12-31 05:00 UTC" in body
    assert steps([alert()], [{**issue("x"), "body": body}]) == []


def test_a_rule_that_cannot_run_is_an_incident():
    broken = alert()
    broken["labels"] = {"alertname": "DatasourceError", "rulename": "App Down"}
    key = "DatasourceError/App-Down"
    assert steps([broken], []) == [("open", key)]
    title, body = incidents.issue_text(key, broken)
    assert title == "Grafana cannot evaluate an alert rule: App-Down"
    assert steps([broken], [{**issue("x"), "body": body}]) == []


# --- docker ---


@integration
def test_rules_fire_when_they_should():
    folder = f"{HERE}:/rules:ro"
    command = ["docker", "run", "--rm", "-v", folder, "-w", "/rules", "--entrypoint", "promtool", PROMETHEUS]
    done = subprocess.run(
        [*command, "test", "rules", "rules_test.yaml"], check=False, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr


@integration
def test_heartbeat_arrives_under_the_name_that_the_rules_use(monkeypatch):
    arguments = ["--config.file=/etc/prometheus/prometheus.yml", "--web.enable-otlp-receiver"]
    command = ["docker", "run", "-d", "--rm", "-p", "127.0.0.1::9090", PROMETHEUS, *arguments]
    container = subprocess.check_output(command, text=True).strip()
    try:
        port = subprocess.check_output(["docker", "port", container, "9090/tcp"], text=True)
        base = f"http://127.0.0.1:{port.split()[0].rsplit(':', 1)[1]}"
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{base}/-/ready", timeout=2)
                break
            except OSError:
                time.sleep(1)
        monkeypatch.setenv("OTLP_ENDPOINT", f"{base}/api/v1/otlp")
        monkeypatch.setenv("OTLP_USER", "1")
        monkeypatch.setenv("OTLP_TOKEN", "made-up")
        heartbeat.main("database-backup")
        query = 'factory_job_success_timestamp_seconds{workflow="database-backup"}'
        url = f"{base}/api/v1/query?query={urllib.parse.quote(query)}"
        [result] = json.load(urllib.request.urlopen(url, timeout=5))["data"]["result"]
        assert abs(float(result["value"][1]) - time.time()) < 60
        assert any(query in rule["expr"] for rule in RULES)
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=False, capture_output=True)


# --- production ---


@live
@pytest.mark.parametrize("address", [app["url"] + path for app in APPS.values() for path in app["paths"]])
def test_address_answers(address):
    # MultiHTTP does not follow redirects, so neither does this.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None

    request = urllib.request.Request(address, headers={"User-Agent": "software-factory-check"})
    try:
        status = urllib.request.build_opener(NoRedirect).open(request, timeout=20).status
    except urllib.error.HTTPError as error:
        status = error.code
    assert status == 200
