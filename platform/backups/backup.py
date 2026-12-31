#!/usr/bin/env python3
"""Back up an app's Supabase project to private storage, and prove that the backup restores.

    backup.py apps                 list the apps that have a backup.toml, as JSON
    backup.py run <app>            dump, encrypt, upload, download again, restore into a throwaway database, compare
    backup.py list <app>           list the stored backups
    backup.py failure <app>        print the newest failure log (on your own machine only)
    backup.py restore <app>        load a backup into an empty Supabase project (TARGET_DB_URL)

This runs in a public repository, so its log is public. Data leaves the machine only after encryption, and errors from
a restore, which can quote rows, are stored encrypted next to the backups instead of printed.

Only the standard library is used, because this process holds the database passwords. It calls docker, age and aws.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICY = tomllib.loads((Path(__file__).parent / "policy.toml").read_text())
IMAGE = os.environ.get("BACKUP_POSTGRES_IMAGE") or POLICY["tools"]["postgres_image"]

# Sign-ins and file names live here. They are saved with every app.
SUPABASE_SCHEMAS = ["auth", "storage"]
# Supabase recreates these in every project. Tables anywhere else must be listed in backup.toml, or the backup fails.
MANAGED_SCHEMAS = [
    "cron", "extensions", "graphql", "graphql_public", "net", "pgbouncer", "pgmq", "pgsodium", "pgsodium_masks",
    "pgtle", "realtime", "supabase_functions", "supabase_migrations", "vault",
]  # fmt: skip
# Live sessions and logs: useless after a restore, and a risk to keep.
SKIPPED_DATA = [
    "auth.audit_log_entries", "auth.flow_state", "auth.mfa_amr_claims", "auth.mfa_challenges", "auth.one_time_tokens",
    "auth.refresh_tokens", "auth.saml_relay_states", "auth.sessions",
]  # fmt: skip


class Failure(Exception):
    """A message that is safe to print. `private` is stored encrypted instead."""

    def __init__(self, message, private=""):
        super().__init__(message)
        self.private = private


def say(message):
    print(message, flush=True)


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise Failure(f"{name} is not set. See docs/runbooks/restore-a-database.md.")
    return value


def run(command, *, step, extra_env=None, show_errors=True, **options):
    done = subprocess.run(
        command, check=False, capture_output=True, env={**os.environ, **(extra_env or {})}, **options
    )
    if done.returncode:
        errors = done.stderr.decode(errors="replace").strip()
        if show_errors:
            raise Failure(f"{step} failed: {errors[-1500:]}")
        raise Failure(f"{step} failed. The details may quote data, so they are not printed.", private=errors)
    return done.stdout


# --- databases ---------------------------------------------------------------------------------------------------


def parse_url(url, *, name):
    """Turn a connection string into PG* variables, so that the password never appears in a process list."""
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port or 5432
    except ValueError:
        host = None
    if not host or not parts.username or not parts.password or not parts.scheme.startswith("postgres"):
        raise Failure(f"{name} is not a complete postgresql:// connection string.")
    if port == 6543:
        raise Failure(f"{name} uses the transaction pooler (port 6543). Use the session pooler, port 5432.")
    local = host in ("127.0.0.1", "localhost")
    return {
        "PGHOST": host,
        "PGPORT": str(port),
        "PGUSER": urllib.parse.unquote(parts.username),
        "PGPASSWORD": urllib.parse.unquote(parts.password),
        "PGDATABASE": parts.path.lstrip("/") or "postgres",
        "PGSSLMODE": "prefer" if local else "require",
        "PGCONNECT_TIMEOUT": "20",
    }


def postgres_tool(database, work, *arguments):
    """The command and environment that run a Postgres tool from the pinned image."""
    names = [part for name in database for part in ("-e", name)]
    user = f"{os.getuid()}:{os.getgid()}"
    mount = f"{work}:/work"
    return [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network",
        "host",
        "--user",
        user,
        "-v",
        mount,
        *names,
        IMAGE,
        *arguments,
    ]


def query(database, work, sql, *, step, show_errors=True):
    command = postgres_tool(database, work, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-f", "-")
    out = run(command, step=step, extra_env=database, show_errors=show_errors, input=sql.encode())
    return out.decode().strip()


@contextmanager
def snapshot(database, work):
    """Hold one read-only transaction open, so that the row counts and the dump see the same moment."""
    command = postgres_tool(database, work, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1")
    session = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, **database},
        text=True,
    )

    def ask(sql):
        lines = []
        try:
            session.stdin.write(f"{sql};\n\\echo __done__\n")
            session.stdin.flush()
            for line in session.stdout:
                if line.strip() == "__done__":
                    return "\n".join(lines)
                lines.append(line.rstrip("\n"))
        except BrokenPipeError:
            pass
        raise Failure(f"reading the database failed: {session.stderr.read().strip()[-1500:]}")

    try:
        ask("begin transaction isolation level repeatable read read only")
        yield ask
    finally:
        session.stdin.close()
        try:
            session.wait(timeout=20)
        except subprocess.TimeoutExpired:
            session.kill()


def quote(names):
    return ", ".join("'" + name.replace("'", "''") + "'" for name in names) or "null"


def count_sql(schemas):
    """Count the rows of every saved table in one statement."""
    return f"""
        select coalesce(json_object_agg(name, rows order by name), '{{}}') from (
          select n.nspname || '.' || c.relname as name,
            (xpath('/row/c/text()', query_to_xml(
              format('select count(*) as c from %I.%I', n.nspname, c.relname), false, true, '')))[1]::text::bigint as rows
          from pg_class c join pg_namespace n on n.oid = c.relnamespace
          where c.relkind = 'r' and n.nspname in ({quote(schemas)})
            and n.nspname || '.' || c.relname not in ({quote(SKIPPED_DATA)})
        ) counted"""


# --- encryption and storage --------------------------------------------------------------------------------------


@contextmanager
def identity_file():
    """The age private key as a file that only this user can read, for as long as it is needed."""
    with tempfile.NamedTemporaryFile("w", prefix="age-") as file:
        file.write(env("BACKUP_AGE_IDENTITY") + "\n")
        file.flush()
        yield file.name


def encrypt(source, target):
    with identity_file() as identity:
        recipient = run(["age-keygen", "-y", identity], step="reading BACKUP_AGE_IDENTITY").decode().strip()
    run(["age", "-r", recipient, "-o", str(target), str(source)], step="encryption")


def decrypt(source, target):
    with identity_file() as identity:
        run(["age", "-d", "-i", identity, "-o", str(target), str(source)], step="decryption")


def storage(*arguments, step):
    endpoint = env("BACKUP_S3_ENDPOINT")
    if "://" not in endpoint:
        endpoint = f"https://{endpoint}"
    region = re.search(r"s3\.([a-z0-9-]+)\.", endpoint)
    settings = {
        "AWS_ACCESS_KEY_ID": env("BACKUP_S3_KEY_ID"),
        "AWS_SECRET_ACCESS_KEY": env("BACKUP_S3_KEY"),
        "AWS_REGION": region[1] if region else "us-east-1",
        "AWS_EC2_METADATA_DISABLED": "true",
        # Not every S3-compatible service accepts the newer checksums that aws adds by default.
        "AWS_REQUEST_CHECKSUM_CALCULATION": "when_required",
        "AWS_RESPONSE_CHECKSUM_VALIDATION": "when_required",
    }
    command = ["aws", "--endpoint-url", endpoint, "--output", "json", "s3api", *arguments]
    out = run(command, step=step, extra_env=settings).strip()
    return json.loads(out) if out else {}


def upload(path, key, *, lock_until=None):
    lock = []
    if lock_until:
        until = lock_until.strftime("%Y-%m-%dT%H:%M:%SZ")
        lock = ["--object-lock-mode", "COMPLIANCE", "--object-lock-retain-until-date", until]
        # S3 requires a checksum on a locked upload.
        digest = hashlib.md5(Path(path).read_bytes(), usedforsecurity=False).digest()
        lock += ["--content-md5", base64.b64encode(digest).decode()]
    bucket = ["--bucket", env("BACKUP_S3_BUCKET"), "--key", key]
    storage("put-object", *bucket, "--body", str(path), *lock, step="upload")
    if (
        lock_until
        and storage("head-object", *bucket, step="reading the lock").get("ObjectLockMode") != "COMPLIANCE"
    ):
        raise Failure("The stored backup is not locked. Was the bucket created with Object Lock enabled?")


def download(key, path):
    storage("get-object", "--bucket", env("BACKUP_S3_BUCKET"), "--key", key, str(path), step="download")


def versions(prefix):
    """Every stored version under a prefix, as (key, version id, when, size)."""
    found = storage(
        "list-object-versions", "--bucket", env("BACKUP_S3_BUCKET"), "--prefix", prefix, step="listing"
    )
    entries = found.get("Versions", []) + found.get("DeleteMarkers", [])
    return [
        (e["Key"], e["VersionId"], datetime.fromisoformat(e["LastModified"]), int(e.get("Size", 0)))
        for e in entries
    ]


def newest_failure(app):
    keys = [key for key, *_ in versions(f"{app}/failures/")]
    if not keys:
        raise Failure(f"There is no failure log for {app}.")
    with tempfile.TemporaryDirectory() as folder:
        sealed, plain = Path(folder) / "log.age", Path(folder) / "log"
        download(max(keys), sealed)
        decrypt(sealed, plain)
        return f"{max(keys)}\n{plain.read_text()}"


def newest_verified(app):
    keys = {key for key, *_ in versions(f"{app}/")}
    good = [key for key in keys if key.endswith(".tar.age") and f"{key}.verified" in keys]
    if not good:
        raise Failure(f"There is no verified backup of {app}.")
    return max(good, key=lambda key: key.rsplit("/", 1)[1])


# --- backup ------------------------------------------------------------------------------------------------------


def read_config(app):
    path = ROOT / "delivery" / "apps" / app / "backup.toml"
    if not re.fullmatch(r"[a-z0-9-]+", app) or not path.is_file():
        raise Failure(f"There is no backup.toml for {app!r}.")
    return tomllib.loads(path.read_text())


def dump(config, database, work):
    """Write database.dump, manifest.json and files/ into `work`."""
    schemas = config["database"]["schemas"] + SUPABASE_SCHEMAS
    buckets = config["storage"]["public_buckets"]
    with snapshot(database, work) as ask:
        stray = ask(f"""
            select string_agg(distinct n.nspname, ', ') from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where c.relkind in ('r', 'p') and n.nspname !~ '^pg_' and n.nspname <> 'information_schema'
              and n.nspname not in ({quote(schemas + MANAGED_SCHEMAS)})""")
        if stray:
            raise Failure(f"These schemas have tables but are not in backup.toml: {stray}")

        objects = []
        if ask("select to_regclass('storage.objects') is not null") == "t":
            objects = json.loads(
                ask("""select coalesce(json_agg(json_build_object(
                    'bucket', bucket_id, 'name', name, 'size', (metadata->>'size')::bigint)), '[]')
                    from storage.objects""")
            )
        stray = sorted({o["bucket"] for o in objects} - set(buckets))
        if stray:
            raise Failure(f"These buckets hold files but are not in backup.toml: {', '.join(stray)}")

        manifest = {
            "taken_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "server_version": ask("show server_version"),
            "schemas": schemas,
            # Those that live in the app's schemas are part of the dump. The others are recreated before a restore.
            "extensions": json.loads(
                ask(f"""select coalesce(json_object_agg(extname, nspname), '{{}}') from pg_extension e
                    join pg_namespace n on n.oid = e.extnamespace
                    where nspname in ({quote([*config["database"]["schemas"], "extensions"])})""")
            ),
            "roles": json.loads(ask("select json_agg(rolname) from pg_roles where rolname !~ '^pg_'")),
            "rows": json.loads(ask(count_sql(schemas))),
            "objects": objects,
        }
        if not any(name.split(".")[0] in config["database"]["schemas"] for name in manifest["rows"]):
            raise Failure("The app's schemas hold no tables. Is this the right database?")

        options = [f"--schema={name}" for name in schemas]
        options += [
            f"--extension={name}" for name, schema in manifest["extensions"].items() if schema in schemas
        ]
        options += [f"--exclude-table-data={name}" for name in SKIPPED_DATA]
        command = ["pg_dump", "-Fc", "--no-owner", "--lock-wait-timeout=30s", "-f", "/work/database.dump"]
        command += [f"--snapshot={ask('select pg_export_snapshot()')}", *options]
        run(postgres_tool(database, work, *command), step="pg_dump", extra_env=database)

    (work / "manifest.json").write_text(json.dumps(manifest))
    fetch_objects(objects, database, work / "files")
    return manifest


def fetch_objects(objects, database, folder):
    base = os.environ.get("SUPABASE_URL") or f"https://{database['PGUSER'].partition('.')[2]}.supabase.co"
    folder.mkdir()
    for number, item in enumerate(objects):
        target = (folder / item["bucket"] / item["name"]).resolve()
        if not target.is_relative_to(folder.resolve()):
            raise Failure("A stored file has a name that points outside its folder.")
        target.parent.mkdir(parents=True, exist_ok=True)
        path = urllib.parse.quote(f"{item['bucket']}/{item['name']}")
        for attempt in range(3):
            try:
                with urllib.request.urlopen(
                    f"{base}/storage/v1/object/public/{path}", timeout=60
                ) as response:
                    target.write_bytes(response.read())
                break
            except OSError as error:
                if attempt == 2:
                    raise Failure(
                        f"Downloading stored file {number + 1} failed: {type(error).__name__}"
                    ) from None
                time.sleep(2**attempt)
        if item["size"] is not None and target.stat().st_size != item["size"]:
            raise Failure(f"Stored file {number + 1} has the wrong size.")


def pack(work, target):
    archive = work / "backup.tar"
    names = ["manifest.json", "database.dump", "files"]
    run(["tar", "-cf", str(archive), "-C", str(work), *names], step="packing")
    encrypt(archive, target)
    archive.unlink()


def unpack(key, work):
    """Download and open a backup. Returns its manifest."""
    download(key, work / "backup.tar.age")
    decrypt(work / "backup.tar.age", work / "backup.tar")
    run(["tar", "-xf", str(work / "backup.tar"), "-C", str(work)], step="unpacking")
    return json.loads((work / "manifest.json").read_text())


def prune(app, now):
    """Delete what is past its keep time. Called only after a new backup has been verified."""
    keep = {
        f"{app}/daily/": "daily_days",
        f"{app}/monthly/": "monthly_days",
        f"{app}/failures/": "daily_days",
    }
    removed = 0
    for prefix, setting in keep.items():
        oldest = now - timedelta(days=POLICY["retention"][setting])
        for key, version, modified, _ in versions(prefix):
            if modified < oldest:
                bucket = ["--bucket", env("BACKUP_S3_BUCKET")]
                storage("delete-object", *bucket, "--key", key, "--version-id", version, step="pruning")
                removed += 1
    return removed


def back_up(app):
    config = read_config(app)
    name = f"{app.upper().replace('-', '_')}_DB_URL"
    database = parse_url(env(name), name=name)
    if not database["PGUSER"].startswith("backup_reader"):
        raise Failure(
            f"{name} must use the backup_reader login, so that backups cannot write or use the app's pool."
        )
    now = datetime.now(UTC)
    stamp = now.strftime("%Y-%m-%dT%H%M%SZ")
    try:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            manifest = dump(config, database, work)
            say(f"dumped {len(manifest['rows'])} tables and {len(manifest['objects'])} stored files")
            sealed = work / "sealed.age"
            pack(work, sealed)
            month = versions(f"{app}/monthly/{now:%Y-%m}")
            first = not any(name.endswith(".verified") for name, *_ in month)
            key = f"{app}/{'monthly' if first else 'daily'}/{stamp}.tar.age"
            upload(sealed, key, lock_until=now + timedelta(days=POLICY["retention"]["lock_days"]))
            say(f"uploaded {key}, {sealed.stat().st_size / 1e6:.1f} MB encrypted")
        drill(key)
        with tempfile.NamedTemporaryFile("w") as marker:
            marker.write(json.dumps({"verified_at": datetime.now(UTC).isoformat(timespec="seconds")}))
            marker.flush()
            upload(marker.name, f"{key}.verified")
        say("restored it into a throwaway database: every table and stored file matches")
        removed = prune(app, now)
        used = sum(size for *_, size in versions(f"{app}/"))
        say(f"removed {removed} expired files; {app} now uses {used / 1e6:.1f} MB")
    except Failure as failure:
        if failure.private:
            try:
                save_private(failure.private, f"{app}/failures/{stamp}.log.age")
            except Failure as second:
                say(f"could not store the details: {second}")
        raise


def save_private(text, key):
    with tempfile.TemporaryDirectory() as folder:
        plain, sealed = Path(folder) / "log", Path(folder) / "log.age"
        plain.write_text(text)
        encrypt(plain, sealed)
        upload(sealed, key)
    say(f"stored the details, encrypted, as {key}")


# --- restore -----------------------------------------------------------------------------------------------------


@contextmanager
def throwaway_database(work):
    password = secrets.token_hex(16)
    command = ["docker", "run", "-d", "--rm", "-e", "POSTGRES_PASSWORD", "-p", "127.0.0.1::5432", IMAGE]
    container = run(command, step="starting the drill database", extra_env={"POSTGRES_PASSWORD": password})
    container = container.decode().strip()
    try:
        port = run(["docker", "port", container, "5432/tcp"], step="finding the drill database").decode()
        port = port.split()[0].rsplit(":", 1)[1]
        database = parse_url(
            f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres", name="the drill database"
        )
        for _ in range(60):
            try:
                query(database, work, "select 1", step="connecting to the drill database")
                break
            except Failure:
                time.sleep(1)
        else:
            raise Failure("The drill database did not start.")
        yield database
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=False, capture_output=True)


def drill(key):
    """Restore a stored backup into an empty Postgres and compare it with what was counted at the source."""
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        manifest = unpack(key, work)
        with throwaway_database(work) as database:
            # Plain Postgres lacks the roles and extensions that every Supabase project starts with.
            roles = "\n".join(
                f'create role "{role}";'
                for role in manifest["roles"]
                if role != "postgres" and '"' not in role
            )
            offered = query(
                database, work, "select name from pg_available_extensions", step="listing extensions"
            )
            extensions = "\n".join(
                f'create extension "{name}" schema extensions;'
                for name, schema in manifest["extensions"].items()
                if schema == "extensions" and name in offered.splitlines()
            )
            setup = f"{roles}\ndrop schema public;\ncreate schema extensions;\n{extensions}"
            query(database, work, setup, step="preparing the drill database")
            # A dump of the public schema includes the schema itself only if its owner or comment was changed.
            contents = run(
                postgres_tool({}, work, "pg_restore", "-l", "/work/database.dump"), step="reading the dump"
            )
            if not re.search(r" SCHEMA - public ", contents.decode()):
                query(database, work, "create schema public", step="preparing the drill database")
            command = ["pg_restore", "--exit-on-error", "--no-owner", "-d", "postgres", "/work/database.dump"]
            tool = postgres_tool(database, work, *command)
            run(tool, step="the restore drill", extra_env=database, show_errors=False)
            restored = json.loads(query(database, work, count_sql(manifest["schemas"]), step="counting rows"))
        compare(manifest, restored, work / "files")


def compare(manifest, restored, files):
    wrong = sorted(
        name for name in manifest["rows"] | restored if manifest["rows"].get(name) != restored.get(name)
    )
    if wrong:
        raise Failure(f"The restored rows do not match the source in: {', '.join(wrong)}")
    found = sum(1 for path in files.rglob("*") if path.is_file())
    if found != len(manifest["objects"]):
        raise Failure(
            f"The backup holds {found} stored files, but the source had {len(manifest['objects'])}."
        )


def restore(app, key, files_to):
    """Load a backup into a new Supabase project. Refuses a database that already has tables."""
    files_to = Path(files_to)
    if files_to.exists() and (not files_to.is_dir() or any(files_to.iterdir())):
        raise Failure(f"{files_to} already exists. Move it away, or name another folder with --files-to.")
    config = read_config(app)
    database = parse_url(env("TARGET_DB_URL"), name="TARGET_DB_URL")
    key = key or newest_verified(app)
    schemas = config["database"]["schemas"]
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        in_use = f"""select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace
                     where c.relkind in ('r', 'p') and n.nspname in ({quote(schemas)})"""
        if query(database, work, in_use, step="checking the target") != "0":
            raise Failure("The target already has tables. Restore only into a new, empty project.")
        if query(database, work, "select count(*) from auth.users", step="checking the target") != "0":
            raise Failure("The target already has users. Restore only into a new, empty project.")
        manifest = unpack(key, work)

        def script(*options):
            command = ["pg_restore", "--no-owner", "-f", "-", *options, "/work/database.dump"]
            return run(postgres_tool({}, work, *command), step="reading the dump").decode()

        extensions = "".join(
            f'create extension if not exists "{name}" schema "{schema}";\n'
            for name, schema in manifest["extensions"].items()
        )
        # A new project already has the public schema and the default grants, and only Supabase may change those.
        listing = run(
            postgres_tool({}, work, "pg_restore", "-l", "/work/database.dump"), step="reading the dump"
        )
        built_in = re.compile(r" DEFAULT ACL | SCHEMA - public | - SCHEMA public ")
        lines = [line for line in listing.decode().splitlines() if not built_in.search(line)]
        (work / "wanted").write_text("\n".join(lines) + "\n")
        app_part = script("-L", "/work/wanted", *[f"--schema={name}" for name in schemas])
        # Everything about sign-in that had rows: accounts, linked Google identities, enrolled second factors.
        accounts = sorted(
            name.removeprefix("auth.")
            for name, rows in manifest["rows"].items()
            if name.startswith("auth.") and rows and name != "auth.schema_migrations"
        )
        sign_ins = ""
        if accounts:
            sign_ins = script("--data-only", "--schema=auth", *[f"--table={name}" for name in accounts])
        # Supabase does not let us switch off triggers one by one. This setting pauses them for the load.
        # Accounts go first, because the app's tables may refer to them.
        sql = (
            f"set session_replication_role = replica;\n{sign_ins}\n"
            f"set session_replication_role = origin;\nset search_path to default;\n{extensions}{app_part}"
        )
        (work / "restore.sql").write_text(sql)
        command = ["psql", "-Xq", "--single-transaction", "-v", "ON_ERROR_STOP=1", "-o", "/dev/null"]
        # A person runs this on their own machine, so errors are shown.
        tool = postgres_tool(database, work, *command, "-f", "/work/restore.sql")
        run(tool, step="the restore", extra_env=database)

        restored = json.loads(query(database, work, count_sql([*schemas, "auth"]), step="counting rows"))
        wrong = sorted(
            name
            for name, rows in manifest["rows"].items()
            if (name.split(".")[0] in schemas or name.removeprefix("auth.") in accounts)
            and restored.get(name) != rows
        )
        if wrong:
            raise Failure(f"The restored rows do not match the backup in: {', '.join(wrong)}")
        say(f"restored {key}, taken at {manifest['taken_at']}; every row count matches")
        if manifest["objects"]:
            files_to.mkdir(parents=True, exist_ok=True)
            run(["cp", "-R", f"{work}/files/.", str(files_to)], step="copying stored files")
            say(
                f"copied {len(manifest['objects'])} stored files to {files_to}; upload them as the runbook describes"
            )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("apps")
    for name in ("run", "list", "restore", "failure"):
        commands.add_parser(name).add_argument("app")
    commands.choices["restore"].add_argument("--key", help="default: the newest verified backup")
    commands.choices["restore"].add_argument("--files-to", default="restored-files")
    arguments = parser.parse_args()
    try:
        if arguments.command == "apps":
            print(json.dumps(sorted(path.parent.name for path in ROOT.glob("delivery/apps/*/backup.toml"))))
        elif arguments.command == "run":
            back_up(arguments.app)
        elif arguments.command == "list":
            stored = sorted(versions(f"{arguments.app}/"))
            keys = {key for key, *_ in stored}
            for key, _, modified, size in stored:
                if key.endswith(".tar.age"):
                    state = "verified" if f"{key}.verified" in keys else "NOT VERIFIED"
                    print(f"{modified:%Y-%m-%d %H:%M}Z  {size / 1e6:8.1f} MB  {state:12}  {key}")
        elif arguments.command == "failure":
            if os.environ.get("GITHUB_ACTIONS"):
                raise Failure("Failure logs can quote data. Read them on your own machine.")
            print(newest_failure(arguments.app))
        else:
            restore(arguments.app, arguments.key, arguments.files_to)
    except Failure as failure:
        sys.exit(f"error: {failure}")
    except Exception as error:  # noqa: BLE001 - A traceback could quote data, and the log is public.
        where = error.__traceback__
        while where.tb_next:
            where = where.tb_next
        file = Path(where.tb_frame.f_code.co_filename).name
        sys.exit(f"error: unexpected {type(error).__name__} at line {where.tb_lineno} of {file}")


if __name__ == "__main__":
    main()
