# Measured sizes can all pass on a page that is unreadable

## What happened

The dinner clock had to suit a phone: large text, large buttons, no sideways scrolling. Its browser test measured each
of these and passed. Yet clock times broke in the middle, `18:0` above `0`, as soon as a dish name was long enough to
squeeze them. The verifier saw it by using the page with ordinary dish names at common phone widths.

## Evidence

- [Pull request 14](https://github.com/jburns24/software-factory/pull/14): the first version passed its
  [`dinner-clock` run](https://github.com/jburns24/software-factory/actions/runs/53212197190) with the defect in it.
- [The test that sees it](../../examples/dinner-clock/test/page.test.mjs) counts the lines that each step time takes at
  three widths. It failed before the fix.

## What changed

The times no longer shrink or wrap. A test of a layout checks what a reader needs, here that a time is on one line, with
content long enough to press on it, and not only the sizes that the request names.
