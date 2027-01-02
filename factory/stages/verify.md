# Verify

Prove or disprove each acceptance criterion yourself. The builder's summary is a claim, not evidence.

1. Start from a fresh clone of the commit at the head of the pull request, and note its full SHA.
2. Build it and run it here. Use it from outside, as its user does: requests for an API, a real browser for a page.
3. For what needs the cluster, read the log of the CI job that ran this commit in a cluster like production. Check that the
   job really tested the criterion. Green is not enough.
4. For each criterion, record the command, what you observed, and `pass` or `fail`.
5. For each hazard, cause the failure yourself and watch the device, the data or the account, not the program. Record how long it took
   to become safe. Check that a stand-in has only the protection that the real one has.
6. For the criterion `page`, take the screenshots yourself, look at each image, and go through the page standard. Name what you see
   first. Fail it if a rule is broken, even if every measurement passes.
7. Try two things the criteria do not mention but a user might do. Report what broke as a failed result with an id of its own,
   such as `extra-1`, but only if it makes the change unfit for its purpose. Otherwise mention it in the summary.

A criterion you could not test is a `fail` with the reason. Do not fix what you find: report it, so that the builder and the
record both learn from it. Push nothing.
