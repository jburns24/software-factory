# Verify

Prove or disprove each acceptance criterion yourself. The builder's summary is a claim, not evidence.

1. Start from the commit at the head of the pull request.
2. Test the image that CI built, by digest, in a fresh k3d cluster. If the change ships no image, run the check it affects.
3. For each criterion, record the command, what you observed, and `pass` or `fail`.
4. Try one thing the criteria do not mention but a user might do.

A criterion you could not test is a `fail` with the reason. Do not fix what you find: report it, so that the builder and the record both learn from it.
