# A second reviewer found what a green build missed

## What happened

The same agent wrote the factory checker and its tests, and everything passed. An automated reviewer from another vendor
then read the pull request and found four real mistakes in the checker. One made it crash on an input that it was meant
to reject politely. The other three let impossible schedules through.

An author's tests cover the cases the author thought of. The missing cases were missing from both the code and the tests.

## Evidence

[Pull request 1](https://github.com/jburns24/software-factory/pull/1) has the four findings and the answer to each.

## What changed

- All four were fixed, each with a new test.
- Review stays advice and is not a gate, as [decision 0005](../decisions/0005-deterministic-gates.md) explains. But every
  comment has to be resolved before a merge, so a finding cannot be ignored quietly.
