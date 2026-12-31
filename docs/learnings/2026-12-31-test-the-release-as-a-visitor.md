# Watch a release as a visitor, not as the tool that runs it

## What happened

Every part of the golden path was documented and configured as its makers describe. The first time we released a good and a
broken version in the test cluster, with simulated visitors asking for pages, several things were wrong:

- **The broken blue-green version went live unchecked, and was reported as healthy.** We applied manifests server-side. That
  replaces a Service's whole selector, and with it the mark that Argo Rollouts uses to tell versions apart. It saw a first
  release each time, and skipped the check.
- **A canary lost its only pod between two steps.** Matching the number of pods to a share of 0% means no pods.
- **A good version was rejected.** The network policy lets a new pod through a moment after it starts, and the check counted
  its own refused connections as the version's errors.
- **Withdrawing a bad canary was slow.** The check ran to its end although every answer was an error, and a visitor who is kept on
  one version saw nothing else meanwhile.

## Evidence

[The tests](../../tests/golden_path/test_golden_path.py) that found these now guard against them.

## What changed

- Applications are applied on the client side, as Argo CD does by default.
- The canary keeps its pod, and a sync during a release sends visitors to the old version.
- The check waits for a first answer, and stops early when a version is plainly broken.
