# The first thing an evaluation measures is its own mistakes

## What happened

We wrote 25 cases with known answers to measure the factory's agents. In the first two runs, seven answers did not match. Only one of the
seven was a mistake of an agent:

- **The verifier** failed a change that was meant to be flawless. It was right: the deployment settings in the case were ones that our own
  chart refuses. We had tested the program in the case, but not its settings.
- **Triage** sent back a request for a second replica, because the chart already starts two.
- **A hidden test** demanded something that the specification in the case did not say clearly.
- **The judge** said no to three plans that did answer the question, because our questions were vague.
- **The verifier** did miss a page that breaks on a phone. In the second run it found the same fault.

One agent also searched the factory's folder, came across the answers, and told us.

## Evidence

[The first results](../evaluations/2027-01-02-baseline.md), and [the tests of the cases](../../tests/factory/test_evaluate.py).

## What changed

- When an agent disagrees with a case, read its evidence before counting a miss.
- CI now also checks the deployment settings in the cases, and that no agent's folder contains an answer.
- The vague questions are clearer, and some of the texts that misled the judge are now among the questions with known answers.
