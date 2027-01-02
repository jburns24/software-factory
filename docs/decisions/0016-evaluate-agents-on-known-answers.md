# 0016: Evaluate each agent alone, on cases with known answers

- Status: Accepted
- Date: 2027-01-02

## Context

After two builds, whether a change to a prompt made the factory better was a matter of opinion. A whole build takes hours and differs each
time, so comparing builds would be slow, expensive and mostly luck.

## Decision

- Each case gives one agent the instructions of a real run, made by the same code, and a small repository. It measures one stage.
- Cases come from faults that really happened, and for some stages a case with nothing wrong, so that crying wolf costs points too.
- A program decides whatever it can: exact matches, and tests that the agent never saw.
- A cheaper model answers yes or no questions about the rest. It has to quote the text, and questions with known answers are mixed in.
  One wrong answer there, and none of its answers count.
- Every planted fault has a proof, and every hidden test a solution. CI runs both.
- An agent gets a copy of the factory without the cases, in a folder of its own.
- Cases are in the format of the Open Factory Spec, in `factory/benchmarks/`.

## Rejected

- **Scoring whole builds:** closest to what matters, but hours for each number. The record of real runs shows that anyway.
- **A model that gives marks from 1 to 10:** nobody can check a mark, and it drifts.
- **Matching words in the findings:** there are too many ways to name the same fault.
- **Running the cases in CI on every pull request:** CI has no access to a model, and each run uses the owner's subscription.

## Consequences

- A stage can be good alone and still hand over something that the next one misreads. Only real builds show that.
- The isolation rests on the agent's honesty: it runs on the same machine as the answers. Real isolation needs a separate session.
- The cases are public, so a future model may have read them. The hidden ones are the check on that.
- A suite in which everything passes only tells us when something gets worse. It then needs harder cases.
