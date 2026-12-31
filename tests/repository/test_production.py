"""Production runs one commit of main. These rules keep that true, and keep a merge from reaching it by accident."""

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
PRODUCTION = ROOT / "delivery/production"


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=False, capture_output=True, text=True)


def test_production_runs_a_commit_that_was_merged():
    commit = yaml.safe_load((PRODUCTION / "release.yaml").read_text())["data"]["commit"]
    assert len(commit) == 40, "a short or a moving name could come to mean something else"
    if git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        pytest.skip("needs the whole history. CI has it")
    assert git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0, f"{commit} is not in main"


def test_applications_are_not_applied_server_side():
    """The cluster tests show what goes wrong otherwise. This says so in a second."""
    spec = yaml.safe_load((PRODUCTION / "apps.yaml").read_text())["spec"]["template"]["spec"]
    assert spec["syncPolicy"]["syncOptions"] == ["RespectIgnoreDifferences=true"]


def test_an_application_folder_is_named_after_its_application():
    """Argo CD takes the name from the folder, and the test cluster takes it from app.yaml."""
    for file in (ROOT / "delivery/apps").glob("*/app.yaml"):
        assert yaml.safe_load(file.read_text())["name"] == file.parent.name


def test_telemetry_leaves_the_cluster_exactly_when_there_are_credentials():
    """With only one of the two, Argo CD could not build the folder, or nothing would arrive and nobody would know."""
    folder = ROOT / "platform/cluster/telemetry"
    on = "export" in yaml.safe_load((folder / "kustomization.yaml").read_text()).get("components", [])
    assert on == (folder / "export/grafana-cloud.yaml").exists()
