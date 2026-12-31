"""Fast checks of the backup rules. The full backup and restore is in test_backup_restore.py."""

import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import backup
import pytest


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("postgresql://backup_reader.ref:pw@pooler.example:6543/postgres", "transaction pooler"),
        ("postgresql://backup_reader.ref@pooler.example:5432/postgres", "not a complete"),
        ("https://backup_reader.ref:pw@pooler.example/postgres", "not a complete"),
        ("postgresql://backup_reader.ref:pw@pooler.example:port/postgres", "not a complete"),
    ],
)
def test_a_bad_address_is_refused_without_printing_it(url, reason):
    with pytest.raises(backup.Failure, match=reason) as caught:
        backup.parse_url(url, name="RECIPES_DB_URL")
    assert "pw" not in str(caught.value) and "pooler.example" not in str(caught.value)


def test_the_app_login_is_refused(monkeypatch):
    monkeypatch.setenv("RECIPES_DB_URL", "postgresql://postgres.ref:pw@pooler.example:5432/postgres")
    with pytest.raises(backup.Failure, match="must use the backup_reader login"):
        backup.back_up("recipes")


def test_an_app_name_cannot_leave_its_folder():
    with pytest.raises(backup.Failure):
        backup.read_config("../apps/recipes")


def test_backups_stay_locked_for_less_time_than_they_are_kept():
    keep = backup.POLICY["retention"]
    assert 0 < keep["lock_days"] < keep["daily_days"] < keep["monthly_days"]


def test_every_app_has_a_complete_config():
    configs = list(Path(backup.ROOT, "delivery/apps").glob("*/backup.toml"))
    assert configs
    for path in configs:
        config = tomllib.loads(path.read_text())
        assert config["database"]["schemas"]
        assert isinstance(config["storage"]["public_buckets"], list)


def test_the_workflow_passes_a_password_for_every_app():
    workflow = Path(backup.ROOT, ".github/workflows/database-backup.yml").read_text()
    for path in Path(backup.ROOT, "delivery/apps").glob("*/backup.toml"):
        app = path.parent.name
        name = f"{app.upper().replace('-', '_')}_DB_URL"
        assert f"{name}: ${{{{ matrix.app == '{app}' && secrets.{name} || '' }}}}" in workflow


def test_a_lost_row_or_file_fails_the_comparison(tmp_path):
    manifest = {"rows": {"public.recipes": 2}, "objects": [{"name": "a.jpg"}]}
    (tmp_path / "a.jpg").write_bytes(b"x")
    backup.compare(manifest, {"public.recipes": 2}, tmp_path)
    with pytest.raises(backup.Failure, match="public.recipes"):
        backup.compare(manifest, {"public.recipes": 1}, tmp_path)
    (tmp_path / "a.jpg").unlink()
    with pytest.raises(backup.Failure, match="stored files"):
        backup.compare(manifest, {"public.recipes": 2}, tmp_path)


def test_pruning_removes_only_what_is_past_its_keep_time(monkeypatch):
    now = datetime(2027, 6, 1, tzinfo=UTC)
    ages = {
        "r/daily/old": 36,
        "r/daily/new": 34,
        "r/monthly/old": 366,
        "r/monthly/new": 200,
        "r/failures/old": 36,
    }
    removed = []
    monkeypatch.setenv("BACKUP_S3_BUCKET", "bucket")
    monkeypatch.setattr(
        backup,
        "versions",
        lambda prefix: [
            (k, "v", now - timedelta(days=d), 1) for k, d in ages.items() if k.startswith(prefix)
        ],
    )
    monkeypatch.setattr(backup, "storage", lambda *arguments, step: removed.append(arguments[4]))
    assert backup.prune("r", now) == 3
    assert sorted(removed) == ["r/daily/old", "r/failures/old", "r/monthly/old"]
