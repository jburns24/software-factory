# A parser that takes the rest for a name answers wrongly, not with an error

## What happened

The dinner clock reads a step as an optional name and then a duration. A duration written in a way it did not know, such as
`roast 2 hrs 15 mins`, did not fail: the name took `roast 2 hrs` and the step lasted 15 minutes. Dinner would have been two
hours late. The tests of bad input passed, because each had nothing a name could swallow. The reviewer found it by trying
other ways to write a time.

## Evidence

- [Pull request 14](https://github.com/jburns24/software-factory/pull/14): the review of commit `5b57d56`, whose checks
  were green.
- [The test that sees it](../../examples/dinner-clock/plan_test.go) failed for every such input before the fix.

## What changed

A step whose name holds a time is refused. Where part of an input is free text, test input that is nearly right, and check
that it is refused and not read as something else.
