# A check is worth nothing until you have seen it fail

## What happened

The first pull request added a checker for the factory definition. A green result could have meant "the definition is
fine" or "the checker looks at nothing". So we broke the definition on purpose, by misspelling a worker's name, and
pushed it to see CI go red. The next commit repaired it.

## Evidence

- [The failed run](https://github.com/jburns24/software-factory/actions/runs/52879259030), which says
  `stage 'verify': worker 'verifyer' does not exist`.
- [The checker's tests](../../tests/factory/test_check_factory.py) break a copy of the real definition in many ways, and
  expect a message that names each mistake.

## What changed

Tests of a check start from the real files and break one thing at a time. The error message is part of what is tested,
because the reader of a red check needs to know what to fix.
