"""The cases are worth nothing if their own answers are wrong, and the scores nothing if a bad result can get a good one."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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


# The cases


@pytest.mark.parametrize("item", CASES, ids=IDS)
def test_a_case_can_be_prepared_and_does_not_give_its_answer_away(item, tmp_path):
    evaluate.prepare(tmp_path, [item], 1)
    prompt = (tmp_path / "t01/prompt.md").read_text()
    ours = item["x-homelab"]
    assert str(tmp_path / "t01/repo") in prompt
    for secret in (
        item["title"],
        item["successCriteria"],
        "real-failure",
        ours["expect"].get("defect"),
    ):
        assert not secret or secret not in prompt
    branches = evaluate.git(tmp_path / "t01/repo", "branch", "--format=%(refname:short)").split()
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


@pytest.mark.parametrize(
    "item", [c for c in CASES if "tests" in c["x-homelab"]["expect"]], ids=lambda c: c["case"]
)
def test_hidden_tests_fail_without_the_solution_and_pass_with_it(item, tmp_path):
    tests, solution = item["x-homelab"]["expect"]["tests"], item["x-homelab"]["solution"]
    repository = tmp_path / "repo"
    evaluate.build_repository(item, repository)
    assert not evaluate.hidden_tests(tests, item, repository, tmp_path / "before")[0]
    if "ref" in solution:
        evaluate.clear(repository)
        evaluate.unpack(evaluate.reference(item, solution["ref"]), repository)
    evaluate.write(solution.get("files", {}), repository)
    evaluate.git(repository, "add", "--all")
    evaluate.git(repository, "commit", "-m", "Solve it")
    passed, said = evaluate.hidden_tests(tests, item, repository, tmp_path / "after")
    assert passed, said


def test_every_suite_with_a_judge_has_known_answers_of_both_kinds():
    import yaml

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
        self.cases = {(c["suite"], c["case"]): c for c in CASES} | {"root": evaluate.CASES}

    def hand_over(self, **result):
        for trial in self.key["trials"]:
            (self.folder / trial["trial"] / "result.json").write_text(
                json.dumps({"summary": "Done.", **result})
            )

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


def test_no_result_scores_nothing(tmp_path):
    review = Measurement(tmp_path, case("review", "nothing-wrong"))
    (tmp_path / "t01/result.json").write_text("I could not do it")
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
