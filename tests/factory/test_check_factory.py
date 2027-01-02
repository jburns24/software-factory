"""The real factory passes, and each way of breaking it is caught with a message that names the mistake."""

import shutil
from pathlib import Path

import pytest
from check_factory import check, cron_problem

REPO = Path(__file__).parents[2]


@pytest.fixture
def root(tmp_path):
    shutil.copytree(REPO / "factory", tmp_path / "factory")
    (tmp_path / "runtime/claude").mkdir(parents=True)
    return tmp_path / "factory"


def test_the_real_factory_is_valid():
    assert check(REPO / "factory") == []


# file, text to replace (None writes the whole file), new text, expected message
BREAKAGES = {
    # Shape
    "unknown key": ("factory.yaml", "description:", "descripton:", "descripton"),
    "wrong spec version": ("factory.yaml", '"0.2.0"', '"0.1"', "'0.2.0' was expected"),
    "duplicate key": ("factory.yaml", "codeForges:", "name: twice\ncodeForges:", "duplicate key 'name'"),
    "invalid yaml": ("runners/cloud-linux.yaml", "{ os", "{{ os", "runners/cloud-linux.yaml"),
    "no frontmatter": ("workers/builder/worker.md", "---\ndesc", "desc", "frontmatter"),
    "misnamed file": ("workers/extra/Worker.md", None, "---\n---\nHi", "not a file"),
    "unknown role": ("workers/builder/worker.md", "implement", "builder", "'builder' is not one of"),
    "linux runner without image": ("runners/cloud-linux.yaml", "dockerImage", "image", "image"),
    "automation with worker and stage": (
        "automations/issue-intake/automation.md",
        "stage: triage",
        "stage: triage\nworker: foreman",
        "automations/issue-intake",
    ),
    # References
    "no foreman": ("workers/foreman/worker.md", "workerRole: foreman", "workerRole: custom", "found 0"),
    "two foremen": ("workers/sre/worker.md", "workerRole: custom", "workerRole: foreman", "found 2"),
    "empty worker prompt": ("workers/sre/worker.md", "Mitigate first, then explain.", "", "is empty"),
    "missing default runner": ("factory.yaml", "runner: cloud-linux", "runner: gone", "'gone' does not"),
    "missing worker runner": ("workers/operator/worker.md", "wsl-operator", "gone", "'gone' does not"),
    "undeclared repository": (
        "workers/sre/worker.md",
        "workerRole: custom",
        "requiredRepos: [{ owner: x, name: y }]",
        "x/y is not declared",
    ),
    "spawnableBy with a blueprint": (
        "workers/sre/worker.md",
        "workerRole: custom",
        "spawnableBy: []",
        "spawnableBy",
    ),
    "shared component": ("workers/sre/worker.md", "workerRole", "extends: a/b\nworkerRole", "'extends'"),
    "shared automation without triggers": (
        "automations/x/automation.md",
        None,
        "---\nextends: a/b\n---\n",
        "'extends'",
    ),
    "extension that is not a mapping": ("runners/x.yaml", None, "x-homelab: yes", "must be a mapping"),
    "key that is not a scalar": ("autonomy.yaml", "app: propose", "[a, b]: propose", "must be a scalar"),
    "missing stage worker": ("factory.yaml", "worker: verifier", "worker: gone", "'gone' does not"),
    "missing stage target": ("factory.yaml", "- stage: verify", "- stage: gone", "goes to 'gone'"),
    "missing start target": ("factory.yaml", "start: { to: triage }", "start: { to: end }", "start goes to"),
    "no way to the end": ("factory.yaml", "to: end", "to: triage", "'end' cannot be reached"),
    "missing prompt file": ("factory.yaml", "stages/verify.md", "stages/gone.md", "does not exist"),
    "prompt outside the factory": ("factory.yaml", "stages/verify.md", "../x.md", "outside the factory"),
    "empty prompt file": ("stages/verify.md", None, "\n", "the stage prompt is empty"),
    "unused prompt file": ("stages/extra.md", None, "Hi", "no blueprint stage uses"),
    "missing automation worker": (
        "automations/release-watch/automation.md",
        "releaser",
        "gone",
        "'gone' does not",
    ),
    "missing automation stage": (
        "automations/issue-intake/automation.md",
        "stage: triage",
        "stage: gone",
        "'gone' does not",
    ),
    "impossible cron": ("automations/nightly-health/automation.md", "7 13", "7 25", "hour '25'"),
    "missing scorer stage": ("scorers/change-quality/scorer.md", "[implement]", "[gone]", "'gone' does not"),
    "scorer that cannot fail": (
        "scorers/change-quality/scorer.md",
        "passingScore: 0.8",
        "passingScore: 0",
        "one failing",
    ),
    "webhook with credential header": (
        "webhooks/x.yaml",
        None,
        "secretName: s\ndeliveryIdHeader: Cookie",
        "credentials",
    ),
    "missing benchmark task": (
        "benchmarks/b/suite.yaml",
        None,
        "name: B\nworker: builder\ntasks: [gone]",
        "'b/gone' does not",
    ),
    "unlisted benchmark task": (
        "benchmarks/b/tasks/t.yaml",
        None,
        "title: T\nprompt: P\nsuccessCriteria: S",
        "no suite.yaml lists",
    ),
    # House rules
    "unknown autonomy level": ("autonomy.yaml", "app: propose", "app: yolo", "'yolo' is not one of"),
    "autonomy without a scope": ("autonomy.yaml", "repositories:", "repos:", "must contain exactly"),
    "autonomy for an unknown repository": ("autonomy.yaml", "/software-factory", "/gone", "is not declared"),
    "missing autonomy file": ("factory.yaml", "autonomy: autonomy.yaml", "autonomy: gone.yaml", "gone.yaml"),
    "missing runtime": ("factory.yaml", "runtime/claude", "runtime/gone", "runtime/gone"),
    "second worker with cluster access": (
        "workers/builder/worker.md",
        "workerRole: implement",
        "workerRole: implement\nrunner: wsl-operator",
        "only one worker may have cluster access",
    ),
    "cluster access by default": (
        "factory.yaml",
        "runner: cloud-linux",
        "runner: wsl-operator",
        "has cluster access",
    ),
}


@pytest.mark.parametrize("file, old, new, expected", BREAKAGES.values(), ids=BREAKAGES.keys())
def test_breakage_is_caught(root, file, old, new, expected):
    path = root / file
    if old is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new)
    else:
        text = path.read_text()
        assert old in text, "the factory changed; update this test"
        path.write_text(text.replace(old, new, 1))
    problems = [f"{where}: {message}" for where, message in check(root)]
    assert any(expected in problem for problem in problems), problems


def test_missing_factory_file(root):
    (root / "factory.yaml").unlink()
    assert ("factory.yaml", "missing") in check(root)


def test_symlinks_are_rejected(root):
    (root / "skills").mkdir(exist_ok=True)
    (root / "skills/link.md").symlink_to(root / "factory.yaml")
    assert any("symlinks" in message for _, message in check(root))


def test_foreman_cannot_work_in_a_nested_scope(root):
    path = root / "factory.yaml"
    old = "      prompt: { file: stages/implement.md }\n"
    nested = (
        "      start: { to: code }\n"
        "      stages:\n"
        "        code: { worker: foreman, prompt: { file: stages/implement.md }, to: end }\n"
    )
    assert old in path.read_text()
    path.write_text(path.read_text().replace(old, nested))
    assert [m for _, m in check(root)] == ["stage 'code': the foreman cannot work inside a nested scope"]


@pytest.mark.parametrize("cron", ["7 13 * * *", "*/15 0-6,22 1 JAN mon-FRI", "@daily"])
def test_valid_cron(cron):
    assert cron_problem(cron) is None


INVALID_CRONS = [
    "60 * * * *",
    "* * 0 * *",
    "* * * 13 *",
    "*/0 * * * *",
    "*/00 * * * *",
    "a * * * *",
    "0 0 * MON *",
    "0 0 * FOO *",
    "0 0 * * JAN",
    "10-5 * * * *",
    "0 0 * * FRI-MON",
]


@pytest.mark.parametrize("cron", INVALID_CRONS)
def test_invalid_cron(cron):
    assert cron_problem(cron)
