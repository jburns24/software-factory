#!/usr/bin/env python3
"""Keep GitHub issues in step with the alerts that are firing in Grafana.

    incidents.py sync            open an issue for each new alert, and note on it when the alert ends or returns
    incidents.py wait <job>      wait until AppDown fires for a job, for the alert drill

An issue stays open after its alert ends, until somebody has written down what was learned. Issues are public, so only
text from rules.yaml goes into them.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request

REPOSITORY = "https://github.com/jburns24/software-factory"
BOT = "github-actions[bot]"
RECOVERED = "recovered"
DRILL = "alert-drill"


def firing_alerts():
    """The active alerts, as {key: alert}. Any error stops the run, so an outage of Grafana closes nothing."""
    url = f"https://{os.environ['GRAFANA_STACK']}.grafana.net/api/alertmanager/grafana/api/v2/alerts"
    request = urllib.request.Request(
        f"{url}?active=true&silenced=false&inhibited=false",
        headers={"Authorization": f"Bearer {os.environ['GRAFANA_VIEWER_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return by_key(json.load(response))


def by_key(alerts):
    found = {}
    for alert in alerts:
        labels = alert["labels"]
        # What it is about, so that two applications with the same problem get an issue each. Grafana renames an
        # alert to DatasourceError when it cannot run the rule.
        parts = [
            labels[part] for part in ("job", "workflow", "namespace", "name", "container") if labels.get(part)
        ]
        subject = "/".join(parts) or labels.get("rulename", "factory").replace(" ", "-")
        found[f"{labels['alertname']}/{subject}"] = alert
    return found


def plan(alerts, issues):
    """Compare alerts with open incident issues. Returns the steps to take, as tuples."""
    known = {}
    for issue in issues:
        marker = re.search(r"<!-- alert: (\S+) -->", issue["body"] or "")
        # Anybody can write an issue in a public repository, so trust only our own.
        if marker and issue["user"]["login"] == BOT:
            known[marker[1]] = issue

    steps = []
    for key, alert in sorted(alerts.items()):
        if key not in known:
            steps.append(("open", key, alert))
        elif RECOVERED in labels_of(known[key]):
            steps.append(("again", known[key]["number"], alert))
    for key, issue in sorted(known.items()):
        if key in alerts:
            continue
        if key.endswith(f"/{DRILL}"):
            steps.append(("close", issue["number"], None))
        elif RECOVERED not in labels_of(issue):
            steps.append(("recovered", issue["number"], None))
    return steps


def labels_of(issue):
    return {label["name"] for label in issue["labels"]}


def issue_text(key, alert):
    notes = alert["annotations"]
    title = notes.get("summary") or key
    if key.startswith("Datasource"):
        title = f"Grafana cannot evaluate an alert rule: {key.split('/')[1]}"
    runbook = notes.get("runbook", "docs/runbooks/respond-to-an-alert.md")
    body = f"""{notes.get("description", "")}

Firing since {alert["startsAt"][:16].replace("T", " ")} UTC. Severity: {alert["labels"].get("severity", "unknown")}.

[What to do]({REPOSITORY}/blob/main/{runbook})

<!-- alert: {key} -->"""
    return title, body


def gh(*arguments):
    done = subprocess.run(["gh", *arguments], check=True, stdout=subprocess.PIPE, text=True)
    return done.stdout


def sync():
    issues = json.loads(gh("api", "repos/{owner}/{repo}/issues?labels=incident&state=open&per_page=100"))
    steps = plan(firing_alerts(), issues)
    if steps:
        color = ["--color", "0E8A16", "--description", "The alert has ended", "--force"]
        gh("label", "create", RECOVERED, *color)
        color = ["--color", "B60205", "--description", "Something in production needs attention", "--force"]
        gh("label", "create", "incident", *color)
    for action, subject, alert in steps:
        number = str(subject)
        if action == "open":
            title, body = issue_text(subject, alert)
            gh("issue", "create", "--label", "incident", "--title", title, "--body", body)
        elif action == "again":
            gh("issue", "edit", number, "--remove-label", RECOVERED)
            gh("issue", "comment", number, "--body", "The alert is firing again.")
        elif action == "recovered":
            gh("issue", "edit", number, "--add-label", RECOVERED)
            text = (
                "The alert has ended. Close this issue once the cause and what we learned are written down."
            )
            gh("issue", "comment", number, "--body", text)
        elif action == "close":
            gh("issue", "close", number, "--comment", "The drill is over.")
        print(f"{action}: {subject}")
    print(f"{len(steps)} changes")


def wait(job, minutes=25):
    start = time.monotonic()
    while time.monotonic() - start < minutes * 60:
        if f"AppDown/{job}" in firing_alerts():
            print(f"AppDown fired for {job} after {(time.monotonic() - start) / 60:.0f} minutes.")
            return
        time.sleep(30)
    sys.exit(f"AppDown did not fire for {job} within {minutes} minutes.")


if __name__ == "__main__":
    if sys.argv[1:] == ["sync"]:
        sync()
    elif sys.argv[1:2] == ["wait"] and len(sys.argv) == 3:
        wait(sys.argv[2])
    else:
        sys.exit(__doc__)
