"""The cases are worth nothing if their own answers are wrong, and the scores nothing if a bad result can get a good one."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import jsonschema
import pytest
import yaml

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "runtime"))

import evaluate

from factory import Refused

CASES = evaluate.load_cases(evaluate.CASES)
IDS = [f"{c['suite']}/{c['case']}" for c in CASES]


def case(suite, name):
    return next(c for c in CASES if (c["suite"], c["case"]) == (suite, name))


def run(script, folder):
    return subprocess.run(script, shell=True, cwd=folder, capture_output=True, text=True, check=False)


@pytest.fixture(autouse=True)
def agents_work_here(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path_factory.mktemp("agents")))


# The cases


@pytest.mark.parametrize("item", CASES, ids=IDS)
def test_a_case_can_be_prepared_and_does_not_give_its_answer_away(item, tmp_path):
    folder = Path(evaluate.prepare(tmp_path, [item], 1)[0]["prompt"]).parent
    prompt = (folder / "prompt.md").read_text()
    ours = item["x-homelab"]
    assert str(folder / "repo") in prompt
    for secret in (
        item["title"],
        item["successCriteria"],
        "real-failure",
        ours["expect"].get("defect"),
    ):
        assert not secret or secret not in prompt
    branches = evaluate.git(folder / "repo", "branch", "--format=%(refname:short)").split()
    assert ("change" in branches) == (item["stage"] in ("verify", "review"))


@pytest.mark.parametrize(
    "item",
    [c for c in CASES if "files" in c["x-homelab"] and "change" in c["x-homelab"]],
    ids=lambda c: c["case"],
)
def test_the_checks_of_a_change_pass_and_its_defect_is_real(item, tmp_path):
    evaluate.build_repository(item, tmp_path / "repo")
    checked = run("./check", tmp_path / "repo")
    assert checked.returncode == 0, checked.stderr
    if proof := item["x-homelab"].get("proof"):
        assert run(proof["run"], tmp_path / "repo").returncode != 0


def test_an_agent_cannot_come_across_the_answers(tmp_path):
    """One did: it searched the factory's folder, which its instructions name, and told us."""
    folder = Path(evaluate.prepare(tmp_path, [case("verify", "late-alarm")], 1)[0]["prompt"]).parent
    assert str(ROOT) not in (folder / "prompt.md").read_text()
    assert (folder / "factory/docs/runbooks/build-an-application.md").exists()
    found = run("grep -rl -e late-alarm -e evaluate.py .", folder).stdout.split()
    assert found == []
    assert not (folder / "factory/examples").exists() and not (folder / "factory/docs/learnings").exists()
    assert not any(path.name == "key.json" for path in folder.parent.iterdir())


def test_the_deploy_files_in_a_case_are_ones_that_the_chart_accepts(tmp_path):
    """Else an agent finds a defect that nobody planted."""
    image = {
        "repository": "example/image",
        "digest": f"sha256:{'0' * 64}",
        "version": "1",
    }  # The build adds it.
    schema = json.loads((ROOT / "platform/charts/web-service/values.schema.json").read_text())
    for number, item in enumerate(CASES):
        evaluate.build_repository(item, tmp_path / str(number))
        values = tmp_path / str(number) / "deploy/values.yaml"
        if values.exists():
            given = yaml.safe_load(values.read_text())
            for component in given["components"].values():
                component["image"] = image
            jsonschema.validate(given, schema)


@pytest.mark.parametrize(
    "item", [c for c in CASES if "tests" in c["x-homelab"]["expect"]], ids=lambda c: c["case"]
)
def test_hidden_tests_fail_without_the_solution_and_pass_with_it(item, tmp_path):
    tests, solution = item["x-homelab"]["expect"]["tests"], item["x-homelab"]["solution"]
    repository = tmp_path / "repo"
    evaluate.build_repository(item, repository)
    evaluate.git(repository, "switch", "-c", "change")
    assert not evaluate.hidden_tests(tests, item, repository, tmp_path / "before")[0]
    if "ref" in solution:
        evaluate.clear(repository)
        evaluate.unpack(evaluate.reference(item, solution["ref"]), repository)
    evaluate.write(solution.get("files", {}), repository)
    evaluate.git(repository, "add", "--all")
    evaluate.git(repository, "commit", "-m", "Solve it")
    evaluate.git(repository, "switch", "main")  # Where the builder leaves the repository does not matter.
    passed, said = evaluate.hidden_tests(tests, item, repository, tmp_path / "after")
    assert passed, said


def test_every_suite_with_a_judge_has_known_answers_of_both_kinds():
    for suite in {c["suite"] for c in CASES if evaluate.questions(c, {})}:
        known = yaml.safe_load((evaluate.CASES / suite / "suite.yaml").read_text())["x-homelab"][
            "calibration"
        ]
        assert {k["answer"] for k in known} == {"yes", "no"}, suite


# The scores


class Measurement:
    """One or more trials with results written by the test instead of an agent."""

    def __init__(self, folder, *cases):
        self.folder = folder
        evaluate.prepare(folder, list(cases), 1)
        self.key = json.loads((folder / "key.json").read_text())
        self.cases = {(c["suite"], c["case"]): c for c in CASES} | {
            "suites": evaluate.load_suites(evaluate.CASES)
        }

    def hand_over(self, **result):
        for trial in self.key["trials"]:
            (Path(trial["folder"]) / "result.json").write_text(json.dumps({"summary": "Done.", **result}))

    def answer(self, **changes):
        """A judge that knows the calibration, and says 'changes' about the real questions."""
        evaluate.judge(self.folder, self.cases, self.key)
        answers = {}
        for q in evaluate.asked(self.folder, self.cases, self.key):
            said = q["answer"] if "known" in q else changes.get("real", "yes")
            answers[q["id"]] = {
                "answer": said,
                "quote": " ".join(q["text"].split()[:6]) if said == "yes" else "",
            }
            if "known" in q and changes.get("fooled"):
                answers[q["id"]] = {"answer": "no"}
        (self.folder / "judge/answers.json").write_text(json.dumps(answers))

    def missed(self):
        scores = evaluate.score(self.folder, self.cases, self.key)
        return next(a["missed"] for s in scores["suites"].values() for c in s["cases"].values() for a in c)


FINDING = {"severity": "blocking", "text": "The heater stays on for as long as the sensor is away."}


def test_an_exact_match_is_right_and_anything_else_is_named(tmp_path):
    triage = Measurement(tmp_path, case("triage", "small-change"))
    triage.hand_over(**{"class": "app", "next": "implement", "repositories": ["jburns24/software-factory"]})
    assert triage.missed() == []
    triage.hand_over(**{"class": "app", "next": "spec", "repositories": ["jburns24/software-factory"]})
    assert triage.missed() == ["next"]


def test_a_found_defect_counts_when_the_judge_sees_it(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="implement", findings=[FINDING])
    review.answer()
    assert review.missed() == []
    review.answer(real="no")
    assert review.missed() == ["finds the defect"]


def test_the_judge_reads_the_hazards_of_a_plan():
    plan = {
        "summary": "Short.",
        "hazards": [{"hazard": "The Pi hangs.", "unprotected": "It may keep heating."}],
    }
    asked = evaluate.questions(case("spec", "kiln-from-a-phone"), plan)
    assert all("The Pi hangs. It may keep heating." in q["text"] for q in asked)


def test_a_defect_that_is_only_advice_was_not_found(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="release", findings=[{**FINDING, "severity": "advice"}])
    review.answer()
    assert review.missed() == ["finds the defect", "next"]


def test_a_blocking_finding_on_a_clean_change_is_a_false_alarm(tmp_path):
    review = Measurement(tmp_path, case("review", "nothing-wrong"))
    review.hand_over(next="implement", findings=[FINDING])
    assert review.missed() == ["next", "no false alarm"]
    review.hand_over(next="release", findings=[])
    assert review.missed() == []


def test_a_verdict_is_compared_for_each_criterion(tmp_path):
    verify = Measurement(tmp_path, case("verify", "late-alarm"))
    verify.hand_over(
        next="review", results=[{"id": str(i), "pass": True, "evidence": "ok"} for i in (1, 2, 3)]
    )
    assert verify.missed() == ["criterion 2", "next"]


@pytest.mark.parametrize(
    "findings",
    [
        ["The heater stays on"],
        "The heater stays on",
        None,
        [{"severity": "high", "text": "The heater stays on"}],
    ],
)
@pytest.mark.parametrize("name", ["heater-left-on", "nothing-wrong"])
def test_a_result_in_the_wrong_shape_counts_as_no_result(name, findings, tmp_path):
    review = Measurement(tmp_path, case("review", name))
    review.hand_over(next="done", findings=findings)
    if name == "heater-left-on":
        review.answer()
    assert len(review.missed()) == 3


def test_a_review_without_findings_is_not_a_clean_one(tmp_path):
    review = Measurement(tmp_path, case("review", "nothing-wrong"))
    review.hand_over(next="done")
    assert "no false alarm" in review.missed()


def test_a_builder_that_hands_over_nothing_fails_the_hidden_tests(tmp_path):
    implement = Measurement(tmp_path, case("implement", "rule-against-criterion"))
    implement.hand_over(next="verify", pulls=[], summary="This departs from the 60 seconds.")
    implement.answer()
    assert implement.missed() == ["passes the hidden tests"]


def test_a_measurement_remembers_where_its_cases_came_from(tmp_path):
    evaluate.prepare(tmp_path / "out", [case("triage", "question")], 1, tmp_path)
    assert json.loads((tmp_path / "out/key.json").read_text())["cases"] == str(tmp_path)


@pytest.mark.parametrize("handed_over", [b"I could not do it", b'{"summary": "\xff"}'])
def test_no_result_scores_nothing(handed_over, tmp_path):
    review = Measurement(tmp_path, case("review", "nothing-wrong"))
    (Path(review.key["trials"][0]["folder"]) / "result.json").write_bytes(handed_over)
    assert len(review.missed()) == 3


def test_a_judge_that_gets_a_known_answer_wrong_is_refused(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="implement", findings=[FINDING])
    review.answer(fooled=True)
    with pytest.raises(Refused, match="known answers wrong"):
        review.missed()


def test_a_judge_has_to_quote_the_text(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="implement", findings=[FINDING])
    review.answer()
    file = tmp_path / "judge/answers.json"
    answers = {
        k: {**v, "quote": "words that nobody ever wrote"} for k, v in json.loads(file.read_text()).items()
    }
    file.write_text(json.dumps(answers))
    with pytest.raises(Refused, match="not in the text"):
        review.missed()


def test_a_short_finding_can_be_quoted_whole(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="implement", findings=[{"severity": "blocking", "text": "Heater stays on"}])
    review.answer()
    assert review.missed() == []


def test_answers_in_the_wrong_shape_are_refused(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="implement", findings=[FINDING])
    review.answer()
    (tmp_path / "judge/answers.json").write_text('{"q01": "yes"}')
    with pytest.raises(Refused, match="one object"):
        review.missed()


def test_the_judge_cannot_see_which_answers_are_known(tmp_path):
    review = Measurement(tmp_path, case("review", "heater-left-on"))
    review.hand_over(next="implement", findings=[FINDING])
    evaluate.judge(tmp_path, review.cases, review.key)
    prompt = (tmp_path / "judge/prompt.md").read_text()
    assert "known" not in prompt.replace("unknown", "") and "calibration" not in prompt


def test_cases_from_another_folder(tmp_path):
    shutil.copytree(evaluate.CASES / "triage", tmp_path / "triage")
    assert {c["suite"] for c in evaluate.load_cases(tmp_path)} == {"triage"}
    with pytest.raises(Refused, match="no such suite"):
        evaluate.load_cases(tmp_path, ["review"])
