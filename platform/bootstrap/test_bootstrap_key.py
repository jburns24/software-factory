"""The sealing key opens every secret in Git, so a wrong or a leaked one has to be noticed at once."""

import base64
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("bootstrap.py")
CERTIFICATE = "platform/cluster/sealed-secrets/sealing-cert.pem"
sys.path.insert(0, str(SCRIPT.parent))

import bootstrap


@pytest.fixture
def repository(tmp_path):
    """An empty copy of the repository, with the script in it."""
    script = tmp_path / "repository/platform/bootstrap/bootstrap.py"
    script.parent.mkdir(parents=True)
    shutil.copy(SCRIPT, script)
    (tmp_path / "repository" / CERTIFICATE).parent.mkdir(parents=True)
    return tmp_path / "repository"


def run(repository, *args):
    command = [sys.executable, repository / "platform/bootstrap/bootstrap.py", *args]
    return subprocess.run(command, check=False, capture_output=True, text=True)


def test_a_new_key_fits_its_certificate_and_only_the_owner_can_read_it(repository, tmp_path):
    key = tmp_path / "sealing.key"
    made = run(repository, "new-key", "--key", key)
    assert made.returncode == 0, made.stderr
    assert key.stat().st_mode & 0o777 == 0o600
    assert "PRIVATE" not in made.stdout + (repository / CERTIFICATE).read_text()
    assert run(repository, "check-key", "--key", key).returncode == 0

    again = run(repository, "new-key", "--key", tmp_path / "second.key")
    assert again.returncode == 1 and "exists" in again.stderr
    assert run(repository, "new-key", "--key", tmp_path / "second.key", "--replace").returncode == 0
    wrong = run(repository, "check-key", "--key", key)
    assert wrong.returncode == 1 and "is not the key" in wrong.stderr


def test_the_key_is_never_written_into_the_public_repository(repository):
    refused = run(repository, "new-key", "--key", repository / "sealing.key")
    assert refused.returncode == 1 and "outside the repository" in refused.stderr
    assert not (repository / "sealing.key").exists()
    assert not (repository / CERTIFICATE).exists()


def test_the_controller_finds_the_key_by_its_label(repository, tmp_path):
    key = tmp_path / "sealing.key"
    run(repository, "new-key", "--key", key)
    secret = json.loads(bootstrap.key_secret(key.read_text(), (repository / CERTIFICATE).read_text()))
    assert secret["metadata"]["labels"] == {bootstrap.KEY_LABEL: "active"}
    assert base64.b64decode(secret["data"]["tls.key"]).decode() == key.read_text()
