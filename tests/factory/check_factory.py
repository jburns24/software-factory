"""Check a factory definition against the Open Factory Spec and this repository's own rules.

    uv run tests/factory/check_factory.py [factory-directory]

Exits 1 and prints one line per problem if the definition is broken. Three layers:

1. Shape: every file is one the spec knows, parses, and matches its JSON Schema.
2. References: the rules in SPEC.md that a schema cannot express, such as "every stage names a real worker".
3. House rules: what this factory adds under `x-homelab`.

Shared components (`extends` and `imports/`) are rejected, because nothing here resolves them yet.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from collections.abc import Hashable
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

SCHEMAS = Path(__file__).parent / "open-factory-spec-v0.2.0"
AUTONOMY_LEVELS = {"propose", "promote-gated", "full"}

NAME = r"(?P<name>[^/@]+)"
RESOURCES = {
    "factory": re.compile(r"factory\.yaml"),
    "worker": re.compile(rf"workers/{NAME}/worker\.md"),
    "automation": re.compile(rf"automations/{NAME}/automation\.md"),
    "runner": re.compile(rf"runners/{NAME}\.yaml"),
    "webhook": re.compile(rf"webhooks/{NAME}\.yaml"),
    "scorer": re.compile(rf"scorers/{NAME}/scorer\.md"),
    "benchmark-suite": re.compile(rf"benchmarks/{NAME}/suite\.yaml"),
    "benchmark-task": re.compile(r"benchmarks/(?P<suite>[^/@]+)/tasks/(?P<name>[^/@]+)\.yaml"),
}
# Files the spec allows but gives no schema, plus our own autonomy.yaml.
OTHER_FILES = re.compile(r"stages/[^/]+\.md|skills/.+|workers/[^/]+/skills/.+|autonomy\.yaml")

CRON_RANGES = [("minute", 0, 59), ("hour", 0, 23), ("day", 1, 31), ("month", 1, 12), ("weekday", 0, 7)]
CRON_NAMES = {
    "month": dict(
        zip(
            ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"],
            range(1, 13),
            strict=True,
        )
    ),
    "weekday": dict(zip(["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"], range(7), strict=True)),
}


class UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys, which plain YAML loaders silently merge."""


def _unique_mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if not isinstance(key, Hashable):
            raise yaml.constructor.ConstructorError(None, None, "a key must be a scalar", key_node.start_mark)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


@dataclass
class File:
    path: str
    data: dict
    body: str = ""


@dataclass
class Factory:
    root: Path
    errors: list[tuple[str, str]] = field(default_factory=list)
    files: dict[str, dict[str, File]] = field(default_factory=lambda: {kind: {} for kind in RESOURCES})

    def error(self, path: str, message: str) -> None:
        self.errors.append((path, message))


def _validators() -> dict[str, Draft202012Validator]:
    schemas = {p.name: json.loads(p.read_text()) for p in SCHEMAS.glob("*.schema.json")}
    registry = Registry().with_resources((name, Resource.from_contents(s)) for name, s in schemas.items())
    # A $ref wrapper gives each schema a base URI, which the originals lack.
    return {
        kind: Draft202012Validator({"$ref": f"{kind}.schema.json"}, registry=registry) for kind in RESOURCES
    }


def _parse(text: str, markdown: bool) -> tuple[dict, str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    body = ""
    if markdown:
        match = re.match(r"---[ \t]*\n(.*?)^---[ \t]*(?:\n|\Z)(.*)", text, re.DOTALL | re.MULTILINE)
        if not match:
            raise ValueError("must start with YAML frontmatter between two '---' lines")
        text, body = match.groups()
    data = yaml.load(text, UniqueKeyLoader)
    if data is None and markdown:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("must contain a single YAML mapping")  # noqa: TRY004 (callers report bad content)
    return data, body


def _leaf_errors(error):
    """Follow anyOf/oneOf to the most specific cause, so that the message names the real mistake."""
    while error.context:
        error = max(error.context, key=lambda e: len(e.absolute_path))
    return error


def load(root: Path) -> Factory:
    factory = Factory(root)
    validators = _validators()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            factory.error(rel, "symlinks are not allowed in a factory")
            continue
        if path.is_dir():
            continue
        kind, match = next(((k, m) for k, p in RESOURCES.items() if (m := p.fullmatch(rel))), (None, None))
        if kind is None:
            if not OTHER_FILES.fullmatch(rel):
                factory.error(rel, "not a file the Open Factory Spec defines, so no tool would read it")
            continue
        try:
            data, body = _parse(path.read_text(encoding="utf-8"), path.suffix == ".md")
        except (ValueError, yaml.YAMLError) as exc:
            factory.error(rel, " ".join(str(exc).split()))
            continue
        for err in validators[kind].iter_errors(data):
            leaf = _leaf_errors(err)
            where = ".".join(str(p) for p in leaf.absolute_path)
            factory.error(rel, f"{where}: {leaf.message}" if where else leaf.message)
        if not isinstance(data.get("x-homelab", {}), dict):
            factory.error(rel, "x-homelab: must be a mapping")
        name = match.groupdict().get("name", kind)
        if kind == "benchmark-task":
            name = f"{match['suite']}/{name}"
        factory.files[kind][name] = File(rel, data, body)
    if not factory.files["factory"] and not factory.errors:
        factory.error("factory.yaml", "missing")
    return factory


def check_no_shared_components(f: Factory) -> None:
    for file in (file for kind in f.files.values() for file in kind.values()):
        if "extends" in file.data:
            f.error(file.path, "'extends' is not supported by this checker yet")


def check_references(f: Factory) -> None:
    main = f.files["factory"]["factory"]
    config = main.data
    workers, runners = f.files["worker"], f.files["runner"]
    blueprint = config.get("blueprint")
    stages = check_blueprint(f, blueprint) if blueprint else {}

    def exists(path, what, name, known):
        if name is not None and name not in known:
            f.error(path, f"{what} {name!r} does not exist")

    # Factory
    forges = config.get("codeForges", [])
    repos = config["repositories"]
    if len(forges) > 1:
        for repo in repos:
            if "codeForge" not in repo:
                f.error(main.path, f"repository {repo['name']!r} must name its codeForge")
    default_forge = forges[0] if len(forges) == 1 else None
    known_repos = Counter((r["owner"], r["name"]) for r in repos)
    known_with_forge = {(r["owner"], r["name"], r.get("codeForge", default_forge)) for r in repos}

    def check_repo(path, repo):
        key = (repo["owner"], repo["name"])
        forge = repo.get("codeForge")
        if key not in known_repos or (forge and (*key, forge) not in known_with_forge):
            f.error(path, f"repository {'/'.join(key)} is not declared in factory.yaml")
        elif known_repos[key] > 1 and not forge:
            f.error(path, f"repository {'/'.join(key)} is on several forges, so codeForge is required")

    defaults_key = "agentDefaults" if "agentDefaults" in config else "workerDefaults"
    defaults = config.get(defaults_key, {})
    exists(main.path, f"{defaults_key}: runner", defaults.get("runner"), runners)
    exists(main.path, "scorerDefaults: runner", config.get("scorerDefaults", {}).get("runner"), runners)

    # Workers
    foremen = [name for name, w in workers.items() if w.data.get("workerRole") == "foreman"]
    if len(foremen) != 1:
        f.error("workers", f"exactly one worker must have workerRole 'foreman', found {len(foremen)}")
    for worker in workers.values():
        exists(worker.path, "runner", worker.data.get("runner"), runners)
        if not worker.body.strip():
            f.error(worker.path, "the prompt after the frontmatter is empty")
        if not any(source.get(key) for source in (worker.data, defaults) for key in ("model", "harness")):
            f.error(worker.path, "no model or harness, here or in workerDefaults")
        if blueprint and "spawnableBy" in worker.data:
            f.error(worker.path, "spawnableBy is not allowed when factory.yaml has a blueprint")
        for name in worker.data.get("spawnableBy", []):
            exists(worker.path, "spawnableBy: worker", name, workers)

    # Repositories used by workers, automations and hooks
    for file in [*workers.values(), *f.files["automation"].values()]:
        for repo in file.data.get("requiredRepos", []):
            check_repo(file.path, repo)
    hook_owners = [(main.path, config), (main.path, defaults), *((w.path, w.data) for w in workers.values())]
    for path, owner in hook_owners:
        for hook in owner.get("hooks", []):
            if "repository" in hook:
                check_repo(path, hook["repository"])
                if hook["path"].startswith("/") or ".." in hook["path"].split("/"):
                    f.error(path, f"hook path {hook['path']!r} must stay inside its repository")
            elif not re.match(r"/|[A-Za-z]:[\\/]", hook["path"]):
                f.error(path, f"hook path {hook['path']!r} must be absolute without a repository")

    # Automations
    for automation in f.files["automation"].values():
        data, path = automation.data, automation.path
        exists(path, "worker", data.get("worker"), workers)
        exists(path, "stage", data.get("stage"), stages)
        exists(path, "runner", data.get("runner"), runners)
        if not automation.body.strip():
            f.error(path, "the run prompt after the frontmatter is empty")
        schedules = [t["schedule"] for t in data["triggers"] if "schedule" in t]
        names = Counter(s.get("name") for s in schedules)
        for name, count in names.items():
            if count > 1:
                f.error(path, "more than one schedule " + (f"is named {name!r}" if name else "has no name"))
        for schedule in schedules:
            if problem := cron_problem(schedule["cron"]):
                f.error(path, f"cron {schedule['cron']!r}: {problem}")

    # Webhooks
    for webhook in f.files["webhook"].values():
        header = webhook.data.get("deliveryIdHeader")
        if header is None:
            continue
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", header):
            f.error(webhook.path, f"deliveryIdHeader {header!r} is not a valid header name")
        elif header.lower() in {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}:
            f.error(webhook.path, f"deliveryIdHeader {header!r} carries credentials")

    # Scorers
    for name, count in Counter(s.data["name"] for s in f.files["scorer"].values()).items():
        if count > 1:
            f.error("scorers", f"{count} scorers are named {name!r}")
    for scorer in f.files["scorer"].values():
        data, path = scorer.data, scorer.path
        for name in data.get("workers", []):
            exists(path, "worker", name, workers)
        for name in data.get("stages", []):
            exists(path, "stage", name, stages)
        exists(path, "runner", data.get("runner"), runners)
        if not scorer.body.strip():
            f.error(path, "the rubric after the frontmatter is empty")
        labels = data.get("labels", [])
        if len({label["value"] for label in labels}) != len(labels):
            f.error(path, "label values must be unique")
        passing = [label["score"] >= data.get("passingScore", 0) for label in labels]
        if labels and (all(passing) or not any(passing)):
            f.error(path, "labels need at least one passing and one failing score")

    # Benchmarks
    suites = f.files["benchmark-suite"]
    for name, count in Counter(s.data["name"] for s in suites.values()).items():
        if count > 1:
            f.error("benchmarks", f"{count} suites are named {name!r}")
    for slug, suite in suites.items():
        exists(suite.path, "worker", suite.data.get("worker"), workers)
        exists(suite.path, "stage", suite.data.get("stage"), stages)
        exists(suite.path, "runner", suite.data.get("correctnessScorer", {}).get("runner"), runners)
        configurations = suite.data.get("configurations", [])
        if len({c["name"] for c in configurations}) != len(configurations):
            f.error(suite.path, "configuration names must be unique")
        for override in (o for c in configurations for o in c.get("workers", [])):
            exists(suite.path, "worker", override["worker"], workers)
        listed = set(suite.data.get("tasks", []))
        for task in listed:
            exists(suite.path, "task", f"{slug}/{task}", f.files["benchmark-task"])
    for key, task in f.files["benchmark-task"].items():
        slug, name = key.split("/")
        if slug not in suites or name not in suites[slug].data.get("tasks", []):
            f.error(task.path, "no suite.yaml lists this task")


def cron_problem(cron: str) -> str | None:
    """The schema checks only the number of fields. This checks the values in them."""
    if cron.strip().startswith("@"):
        return None
    for value, (label, low, high) in zip(cron.split(), CRON_RANGES, strict=True):
        names = CRON_NAMES.get(label, {})
        for part in value.split(","):
            match = re.fullmatch(r"(?:\*|([0-9A-Za-z]+)(?:-([0-9A-Za-z]+))?)(?:/([0-9]+))?", part)
            if not match or (match[3] and int(match[3]) == 0):
                return f"{part!r} is not a valid {label}"
            bounds = []
            for bound in filter(None, match.group(1, 2)):
                number = int(bound) if bound.isdigit() else names.get(bound.upper())
                if number is None or not low <= number <= high:
                    return f"{label} {bound!r} is outside {low}-{high}"
                bounds.append(number)
            if bounds != sorted(bounds):
                return f"{label} range {part!r} runs backwards"
    return None


def check_blueprint(f: Factory, blueprint: dict) -> dict[str, dict]:
    """Check the workflow graph and return every stage by name."""
    path = f.files["factory"]["factory"].path
    workers = f.files["worker"]
    all_stages: dict[str, dict] = {}
    prompt_files = set()

    if "extends" in blueprint:
        f.error(path, "blueprint: 'extends' is not supported by this checker yet")
        return all_stages

    root_worker = blueprint["worker"]
    if root_worker not in workers or workers[root_worker].data.get("workerRole") != "foreman":
        f.error(path, f"blueprint: worker {root_worker!r} must be the foreman")

    def targets(edges):
        return [edges] if isinstance(edges, str) else [edge["stage"] for edge in edges]

    def check_scope(scope: dict, label: str, containing: tuple[str, ...]) -> None:
        stages = scope["stages"]
        for target in targets(scope["start"]["to"]):
            if target not in stages:
                f.error(path, f"{label}: start goes to {target!r}, which is not a stage here")
        for name, stage in stages.items():
            where = f"stage {name!r}"
            if name in all_stages:
                f.error(path, f"{where} is defined twice")
            all_stages[name] = stage
            for target in targets(stage["to"]):
                if target != "end" and target not in stages:
                    f.error(path, f"{where} goes to {target!r}, which is not a stage here")
            if "extends" in stage:
                f.error(path, f"{where}: 'extends' is not supported by this checker yet")
                continue
            worker = stage["worker"]
            if worker not in workers:
                f.error(path, f"{where}: worker {worker!r} does not exist")
            if len(containing) > 1 and worker == root_worker:
                f.error(path, f"{where}: the foreman cannot work inside a nested scope")
            if "stages" in stage:
                if worker in containing:
                    f.error(path, f"{where}: worker {worker!r} would contain itself")
                check_scope(stage, where, (*containing, worker))
            elif isinstance(stage["prompt"], dict):
                check_prompt_file(where, stage["prompt"]["file"])

        reached, queue = set(), targets(scope["start"]["to"])
        while queue:
            name = queue.pop()
            if name not in reached:
                reached.add(name)
                queue += targets(stages[name]["to"]) if name in stages else []
        if "end" not in reached:
            f.error(path, f"{label}: 'end' cannot be reached from start")

    def check_prompt_file(where: str, name: str) -> None:
        file = (f.root / name).resolve()
        if not file.is_relative_to(f.root.resolve()):
            f.error(path, f"{where}: prompt file {name!r} is outside the factory")
        elif not file.is_file():
            f.error(path, f"{where}: prompt file {name!r} does not exist")
        elif not file.read_text(encoding="utf-8").strip():
            f.error(name, "the stage prompt is empty")
        prompt_files.add(file)

    check_scope(blueprint, "blueprint", (root_worker,))
    for file in sorted((f.root / "stages").glob("*.md")):
        if file.resolve() not in prompt_files:
            f.error(f"stages/{file.name}", "no blueprint stage uses this prompt")
    return all_stages


def check_house_rules(f: Factory) -> None:
    main = f.files["factory"]["factory"]
    config = main.data
    ours = config.get("x-homelab", {})

    # Every change class has a known autonomy level.
    name = ours.get("autonomy")
    if not name or not (f.root / name).is_file():
        f.error(main.path, f"x-homelab.autonomy: file {name!r} does not exist")
    else:
        try:
            data, _ = _parse((f.root / name).read_text(encoding="utf-8"), markdown=False)
            classes = data.get("classes")
            scope = data.get("repositories")
            if set(data) != {"classes", "repositories"}:
                raise ValueError("must contain exactly 'repositories' and 'classes'")
            if not isinstance(classes, dict) or not classes or not isinstance(scope, list):
                raise ValueError("needs a list of 'repositories' and a non-empty 'classes' mapping")
            declared = {f"{r['owner']}/{r['name']}" for r in config["repositories"]}
            for repo in scope:
                if repo not in declared:
                    f.error(name, f"repository {repo!r} is not declared in factory.yaml")
            for change_class, level in classes.items():
                if level not in AUTONOMY_LEVELS:
                    f.error(name, f"{change_class}: {level!r} is not one of {sorted(AUTONOMY_LEVELS)}")
        except (ValueError, yaml.YAMLError) as exc:
            f.error(name, " ".join(str(exc).split()))

    runtime = ours.get("runtime")
    if not runtime or not (f.root / runtime).is_dir():
        f.error(main.path, f"x-homelab.runtime: directory {runtime!r} does not exist")

    # Cluster credentials stay with one worker, which must ask for them by name.
    privileged = {n for n, r in f.files["runner"].items() if r.data.get("x-homelab", {}).get("clusterAccess")}
    holders = [n for n, w in f.files["worker"].items() if w.data.get("runner") in privileged]
    if len(holders) > 1:
        f.error("workers", f"only one worker may have cluster access, found {sorted(holders)}")
    borrowers = [
        (main.path, config.get(k, {})) for k in ("workerDefaults", "agentDefaults", "scorerDefaults")
    ]
    borrowers += [(x.path, x.data) for k in ("automation", "scorer") for x in f.files[k].values()]
    borrowers += [(s.path, s.data.get("correctnessScorer", {})) for s in f.files["benchmark-suite"].values()]
    for path, data in borrowers:
        if data.get("runner") in privileged:
            f.error(path, f"runner {data['runner']!r} has cluster access, so only a worker file may name it")


def check(root: Path) -> list[tuple[str, str]]:
    factory = load(root)
    # The later layers rely on the shapes that the first one guarantees, and on nothing being inherited.
    if not factory.errors:
        check_no_shared_components(factory)
    if not factory.errors:
        check_references(factory)
        check_house_rules(factory)
    return factory.errors


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "factory")
    errors = check(root)
    for path, message in errors:
        print(f"{root / path}: {message}")
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::error file={root / path}::{message}")
    print(f"{len(errors)} problem(s) in {root}" if errors else f"{root} is valid")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
