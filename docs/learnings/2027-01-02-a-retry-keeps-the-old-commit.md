# A retry keeps the old commit, even when it is told to refresh

## What happened

A new test promoted a version that the cluster rightly refused, and then the correction. The refusal worked. The correction did not
arrive: Argo CD kept retrying the refused promotion, although our settings told it to use the latest revision for a retry.

That setting looks up the name of the revision again. It helps when the name is a branch. Here it is a commit, because production follows a
pinned one, and an automatic sync copies the whole source into the attempt. So every retry was of the same old commit, for up to half
an hour, and a correction had to wait.

## Evidence

- The test is `test_a_version_whose_needs_are_missing_never_starts` in [the rebuild tests](../../tests/bootstrap/test_bootstrap.py).
- [Argo CD's controller](https://github.com/argoproj/argo-cd/blob/v3.6.7/controller/appcontroller.go): `autoSync` stores the sources, and
  a retry clears only the revisions.

## What changed

- An application is retried for about five minutes instead of half an hour. The test waits for the correction.
- Platform components keep the longer time, because a rebuild needs it: they wait for each other. Their corrections can be late.
- Test the way out of a failure too. Every earlier test of a bad version passed, because those were applied and then withdrawn.
