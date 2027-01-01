# Verify

Prove or disprove each acceptance criterion yourself. The builder's summary is a claim, not evidence.

1. Start from a fresh clone of the commit at the head of the pull request, and note its full SHA.
2. Build it and run it here. Use it from outside, as its user does: requests for an API, a real browser for a page.
3. For what needs the cluster, read the log of the CI job that ran this commit in a cluster like production. Check that the
   job really tested the criterion. Green is not enough.
4. For each criterion, record the command, what you observed, and `pass` or `fail`.
5. Try two things the criteria do not mention but a user might do. Report what broke as a failed result with an id of its own,
   such as `extra-1`, but only if it makes the change unfit for its purpose. Otherwise mention it in the summary.

A criterion you could not test is a `fail` with the reason. Do not fix what you find: report it, so that the builder and the
record both learn from it. Push nothing.
