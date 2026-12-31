"""A required check that no workflow reports would block every merge, so keep the two in step."""

import json
from pathlib import Path

import yaml

GITHUB = Path(__file__).parents[2] / ".github"


def test_required_checks_match_the_jobs_that_run_on_every_pull_request():
    rules = {r["type"]: r for r in json.loads((GITHUB / "rulesets/main.json").read_text())["rules"]}
    required = {c["context"] for c in rules["required_status_checks"]["parameters"]["required_status_checks"]}
    workflow = yaml.safe_load((GITHUB / "workflows/check.yml").read_text())
    assert workflow[True]["pull_request"] is None, (
        "a path or branch filter would leave a required check waiting"
    )
    assert required == {job.get("name", key) for key, job in workflow["jobs"].items()}
