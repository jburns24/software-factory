"""Back up a throwaway Supabase database, restore it, and break it on purpose.

Needs docker, age and aws, and takes about a minute, so it runs only when BACKUP_INTEGRATION=1:

    BACKUP_INTEGRATION=1 uv run --group backups pytest platform/backups
"""

import functools
import http.server
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest

if not os.environ.get("BACKUP_INTEGRATION"):
    pytest.skip("set BACKUP_INTEGRATION=1 to run", allow_module_level=True)

HERE = Path(__file__).parent
SUPABASE = (
    "supabase/postgres:17.6.1.063@sha256:178f0976b54a39237096bfa310c1a352dbc82fb1b08dda45cdb8acb5d40c1426"
)
BUCKET = "test-backups"
PHOTO = b"not really a photo"
SECRET_ROW = "aunt-may-secret-soup"

# What the storage service adds to a project, cut down to what a dump has to cope with.
STORAGE = """
create type storage.buckettype as enum ('STANDARD', 'ANALYTICS');
create table storage.buckets (id text primary key, name text not null, public boolean, type storage.buckettype not null default 'STANDARD');
create table storage.objects (id uuid primary key default extensions.uuid_generate_v4(), bucket_id text references storage.buckets,
  name text, metadata jsonb, path_tokens text[] generated always as (string_to_array(name, '/')) stored);
create function storage.touch() returns trigger language plpgsql as 'begin return new; end';
create trigger touch before update on storage.objects for each row execute function storage.touch();
alter table storage.objects enable row level security;
create table auth.mfa_factors (id uuid primary key, user_id uuid not null references auth.users on delete cascade);
grant all on auth.mfa_factors to postgres;
grant all on all tables in schema storage to supabase_storage_admin, service_role, postgres;
"""

APP = f"""
create extension pg_trgm schema public;
create extension citext schema extensions;
create table public.recipes (id uuid primary key default gen_random_uuid(), title text not null, category text[] not null, body jsonb, tag extensions.citext);
create index on public.recipes using gin (title gin_trgm_ops);
create function public.set_updated_at() returns trigger language plpgsql as 'begin return new; end';
create trigger set_updated_at before update on public.recipes for each row execute function public.set_updated_at();
alter table public.recipes enable row level security;
create policy "readable" on public.recipes for select to anon, authenticated using (true);
insert into public.recipes (title, category) values ('{SECRET_ROW}', '{{dinner}}'), ('toast', '{{breakfast}}');
create table public.empty_table (id bigint generated always as identity primary key);
insert into storage.buckets values ('recipe-images', 'recipe-images', true);
insert into storage.objects (bucket_id, name, metadata) values ('recipe-images', 'dinner/soup 1.jpg', '{{"size": {len(PHOTO)}}}');
insert into auth.users (instance_id, id, email) values (gen_random_uuid(), gen_random_uuid(), 'someone@example.com');
insert into auth.mfa_factors select gen_random_uuid(), id from auth.users;
create table public.favorites (user_id uuid not null references auth.users);
insert into public.favorites select id from auth.users;
"""


class Supabase:
    """A Postgres with everything Supabase puts in a new project."""

    def __init__(self):
        command = [
            "docker",
            "run",
            "-d",
            "--rm",
            "-e",
            "POSTGRES_PASSWORD=admin",
            "-p",
            "127.0.0.1::5432",
            SUPABASE,
        ]
        self.container = subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()
        port = subprocess.run(
            ["docker", "port", self.container, "5432/tcp"], check=True, capture_output=True, text=True
        )
        self.port = port.stdout.split()[0].rsplit(":", 1)[1]
        for _ in range(90):
            # The first start runs setup scripts and restarts, so wait for the last one to finish.
            health = [
                "docker",
                "exec",
                self.container,
                "psql",
                "-h",
                "127.0.0.1",
                "-U",
                "supabase_admin",
                "postgres",
            ]
            ready = subprocess.run(
                [*health, "-Atc", "select 1 from pg_roles where rolname = 'supabase_etl_admin'"],
                check=False,
                capture_output=True,
            )
            logs = subprocess.run(
                ["docker", "logs", self.container], check=False, capture_output=True, text=True
            )
            if ready.stdout.strip() == b"1" and "init process complete" in (logs.stdout + logs.stderr):
                break
            time.sleep(1)
        self.sql(STORAGE)

    def sql(self, text, user="supabase_admin"):
        command = ["docker", "exec", "-i", self.container, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1"]
        command += ["-h", "127.0.0.1", "-U", user, "postgres"]
        done = subprocess.run(command, input=text, check=False, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def url(self, user, password):
        return f"postgresql://{user}:{password}@127.0.0.1:{self.port}/postgres"

    def stop(self):
        subprocess.run(["docker", "rm", "-f", self.container], check=False, capture_output=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def databases():
    started = [None, None]
    threads = [threading.Thread(target=lambda i=i: started.__setitem__(i, Supabase())) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    yield started
    for database in started:
        if database:
            database.stop()


@pytest.fixture(scope="module")
def world(databases, tmp_path_factory):
    """The source project, S3 storage with Object Lock, the file server and the settings of the workflow."""
    source = databases[0]
    source.sql(APP)
    password = source.sql((HERE / "create_reader.sql").read_text(), user="postgres")
    assert re.fullmatch(r"[0-9a-f]{64}", password)

    files = tmp_path_factory.mktemp("files")
    photo = files / "storage/v1/object/public/recipe-images/dinner/soup 1.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(PHOTO)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=files))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    log = open(tmp_path_factory.mktemp("moto") / "log", "w")  # noqa: SIM115
    moto = subprocess.Popen(["moto_server", "-p", "5599"], stdout=log, stderr=log)
    for _ in range(60):
        try:
            urllib.request.urlopen("http://127.0.0.1:5599/moto-api/", timeout=1)
            break
        except OSError:
            time.sleep(0.5)

    identity = subprocess.run(["age-keygen"], check=True, capture_output=True, text=True).stdout.splitlines()[
        -1
    ]
    settings = {
        **os.environ,
        "BACKUP_S3_ENDPOINT": "http://127.0.0.1:5599",
        "BACKUP_S3_BUCKET": BUCKET,
        "BACKUP_S3_KEY_ID": "test",
        "BACKUP_S3_KEY": "test",
        "BACKUP_AGE_IDENTITY": identity,
        "SUPABASE_URL": f"http://127.0.0.1:{server.server_port}",
        "RECIPES_DB_URL": source.url("backup_reader", password),
    }
    aws(settings, "create-bucket", "--object-lock-enabled-for-bucket")
    yield settings, source, databases[1]
    moto.terminate()
    server.shutdown()


def aws(settings, *arguments):
    keys = {"AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test", "AWS_REGION": "us-east-1"}
    command = [
        "aws",
        "--endpoint-url",
        settings["BACKUP_S3_ENDPOINT"],
        "s3api",
        *arguments,
        "--bucket",
        BUCKET,
    ]
    return subprocess.run(command, env={**settings, **keys}, check=False, capture_output=True, text=True)


def backup(settings, *arguments, **changes):
    command = ["python3", str(HERE / "backup.py"), *arguments]
    done = subprocess.run(command, env={**settings, **changes}, check=False, capture_output=True, text=True)
    output = done.stdout + done.stderr
    # The log of the real workflow is public.
    for private in (SECRET_ROW, "someone@example.com", settings["BACKUP_AGE_IDENTITY"]):
        assert private not in output
    return done.returncode, output


def stored(settings):
    return [
        v["Key"] for v in json.loads(aws(settings, "list-object-versions").stdout or "{}").get("Versions", [])
    ]


def failure_log(settings):
    command = ["python3", str(HERE / "backup.py"), "failure", "recipes"]
    local = {**settings, "GITHUB_ACTIONS": ""}
    done = subprocess.run(command, env=local, check=False, capture_output=True, text=True)
    return done.stdout + done.stderr


def test_backup_restores_into_a_new_project(world, tmp_path):
    settings, source, target = world
    code, output = backup(settings, "run", "recipes")
    assert code == 0, output + failure_log(settings)
    assert "every table and stored file matches" in output
    [key] = [k for k in stored(settings) if k.endswith(".tar.age")]
    assert key.startswith("recipes/monthly/") and f"{key}.verified" in stored(settings)

    # Stored data is encrypted, and nobody can delete it early.
    aws(settings, "get-object", "--key", key, str(tmp_path / "stolen"))
    stolen = (tmp_path / "stolen").read_bytes()
    assert stolen.startswith(b"age-encryption.org/v1") and SECRET_ROW.encode() not in stolen
    version = json.loads(aws(settings, "list-object-versions", "--prefix", key).stdout)["Versions"][0][
        "VersionId"
    ]
    assert "AccessDenied" in aws(settings, "delete-object", "--key", key, "--version-id", version).stderr

    # The second backup in a month is a daily one.
    code, output = backup(settings, "run", "recipes")
    assert code == 0 and "uploaded recipes/daily/" in output, output

    files = tmp_path / "files"
    target_url = target.url("postgres", "admin")
    code, output = backup(settings, "restore", "recipes", "--files-to", str(files), TARGET_DB_URL=target_url)
    assert code == 0, output
    check = "select title from public.recipes order by title; select email from auth.users; select * from auth.mfa_factors"
    assert target.sql(check) == source.sql(check)
    assert target.sql("set role anon; select count(*) from public.recipes") == "2"
    assert (files / "recipe-images/dinner/soup 1.jpg").read_bytes() == PHOTO

    # A folder that is in use stops the restore before it touches the database.
    code, output = backup(settings, "restore", "recipes", "--files-to", str(files), TARGET_DB_URL=target_url)
    assert code != 0 and "Move it away" in output
    other = str(tmp_path / "other")
    code, output = backup(settings, "restore", "recipes", "--files-to", other, TARGET_DB_URL=target_url)
    assert code != 0 and "already has tables" in output


def test_the_backup_login_cannot_write(world):
    settings, _, _ = world
    write = "set default_transaction_read_only = off; begin read write; delete from public.recipes"
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "host",
        SUPABASE,
        "psql",
        settings["RECIPES_DB_URL"],
        "-c",
        write,
    ]
    done = subprocess.run(command, check=False, capture_output=True, text=True)
    assert "permission denied" in done.stderr


@pytest.mark.parametrize(
    ("break_it", "mend_it", "reason"),
    [
        (
            "create schema extra; create table extra.t ()",
            "drop schema extra cascade",
            "schemas have tables but are not in backup.toml: extra",
        ),
        (
            "insert into storage.buckets values ('b', 'b', true); insert into storage.objects (bucket_id, name) values ('b', 'x')",
            "delete from storage.objects where bucket_id = 'b'; delete from storage.buckets where id = 'b'",
            "buckets hold files but are not in backup.toml: b",
        ),
        (
            "insert into storage.objects (bucket_id, name) values ('recipe-images', 'gone.jpg')",
            "delete from storage.objects where name = 'gone.jpg'",
            "Downloading stored file",
        ),
        (
            # A rule that was tightened after the row was written: the dump works, the restore cannot, and the
            # error quotes the row.
            f"""create function public.fine(text) returns boolean language sql immutable as 'select true';
            create table public.c (x text check (public.fine(x))); insert into public.c values ('{SECRET_ROW}');
            create or replace function public.fine(text) returns boolean language sql immutable as 'select false'""",
            "drop table public.c; drop function public.fine",
            "the restore drill failed. The details may quote data",
        ),
    ],
)
def test_an_incomplete_backup_fails_and_is_not_marked_verified(world, break_it, mend_it, reason):
    settings, source, _ = world
    verified = [key for key in stored(settings) if key.endswith(".verified")]
    source.sql(break_it)
    try:
        code, output = backup(settings, "run", "recipes")
    finally:
        source.sql(mend_it)
    assert code != 0 and reason in output, output
    assert [key for key in stored(settings) if key.endswith(".verified")] == verified
    if "restore drill" in reason:
        assert SECRET_ROW in failure_log(settings)


def test_a_wrong_password_fails(world):
    settings, source, _ = world
    code, output = backup(settings, "run", "recipes", RECIPES_DB_URL=source.url("backup_reader", "wrong"))
    assert code != 0 and "password authentication failed" in output
