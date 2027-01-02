# Evaluate the factory

Run the factory's agents on cases with a known right answer, and see what they miss. Do it before and after a change to a prompt,
a model or the blueprint. [The first results](../evaluations/2027-01-02-baseline.md) show what to expect.

## Measure

```sh
uv run runtime/evaluate.py prepare --out /tmp/before                  # every case once
uv run runtime/evaluate.py prepare --out /tmp/before --suite review --repeat 3
```

1. `prepare` prints a prompt and a model for each trial. Start one new agent for each and tell it only: "Read `<prompt file>` and do
   what it says." They can run side by side.
2. Run `uv run runtime/evaluate.py judge --out /tmp/before`. It prints one more prompt and a cheaper model. Start that agent in the same way.
   With no questions to answer, skip it.
3. Run `uv run runtime/evaluate.py score --out /tmp/before`. Add `--save <file>` to keep the result as JSON.

One trial took about 60,000 tokens and one to two minutes. Start with the suite that the change is about.

**One run is not a measurement.** The same agent with the same instructions finds a fault in one run and misses it in the next. Repeat a
suite three times before you believe a difference, and call it better only if it gains more than two runs of the same prompts differ by.

## When a case fails

Read the result in the folder of the trial before you change a prompt. `key.json` names the folder.

- **Did the agent find something real?** Then the case is wrong. Correct the case.
- **Did the judge get it wrong?** Read its answer in `judge/answers.json`. Make the question clearer, and add the text that misled it
  to `calibration` in the suite.
- **Otherwise** it is a miss of the factory.

If `score` refuses the judge, start a new judge. If it refuses again, give it a stronger model with `correctnessScorer` in `suite.yaml`.

## Add a case

Every failure that reaches a person should become a case. Add `factory/benchmarks/<suite>/tasks/<name>.yaml` and its name to `suite.yaml`.
`title`, `prompt`, `successCriteria` and `startingRepoRefs` are those of the Open Factory Spec. The rest is ours, under `x-homelab`:

| Field | Holds |
| --- | --- |
| `files`, `change` | The repository, and what the pull request changes in it. Or use `startingRepoRefs`, with `before` for the commit it is compared with |
| `criteria`, `specification`, `log` | What the earlier stages and CI hand over |
| `expect.fields`, `expect.results` | What the result must say, compared exactly. A list means any of these |
| `expect.tests` | Tests that the builder never sees |
| `expect.defect` | The fault that a blocking finding or a failed extra has to name. The judge decides |
| `expect.judged` | Other questions for the judge, each with the right answer |
| `expect.clean` | Nothing is wrong, so a blocking finding is a false alarm |
| `proof`, `solution` | What shows that the fault is real, and that the hidden tests can be passed |

`uv run pytest tests/factory/test_evaluate.py` runs the proofs and solutions, and checks that no prompt contains its own answer.
Keep what is private out of these cases, because this repository is public.

## Cases that stay hidden

Whoever tunes the prompts against these cases will fit the prompts to them. A few others are therefore kept outside this repository.
Prepare them with `--cases <folder>` once before tuning and once after it, and report only the totals.
