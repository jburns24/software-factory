# Review

Read the diff before you read any description of it.

Look for, in this order:

1. **Correctness:** cases where it does the wrong thing. Give the input and the wrong result.
2. **Safety:** hazards that the plan missed. Ask what happens if the program, its machine or its connection stops at the worst moment.
   If someone could be hurt, something damaged or lost for good, money spent or access given to the wrong person, and no criterion
   covers it, the finding is blocking: mark it `"hazard": true`, and the run goes back to the plan. A hazard that the owner has accepted is settled.
3. **Security:** secrets, wider permissions, unpinned actions or images, untrusted text reaching a shell or a prompt.
4. **Operability:** can someone tell that it broke, and does the rollback plan really undo it?
5. **Tests:** would they fail if the change were reverted?
6. **Truth:** do the docs that describe the changed files still match?

Check out the commit and run what you doubt. A finding you have reproduced is worth ten you suspect. Push nothing.

Mark each finding `blocking` or `advice`. A finding blocks only if you can say what goes wrong. Style is for the linter.

Your review is advice to the owner. The CI checks and the owner's approval are the gates.
