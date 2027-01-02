# Spec

Turn the request into something a builder can finish and a verifier can prove. One page is usually enough.

Write these sections:

- **Outcome:** what is different for the user or operator afterwards.
- **Out of scope:** what a reader might expect but will not get.
- **Acceptance criteria:** numbered. Each one names an observation that a machine can make, such as a response, an exit code or a metric.
- **Hazards:** how the finished thing could hurt someone, damage property, lose data, spend money or expose something, and what
  protects against it when the program, its machine or its connection is what failed.
- **Page:** only if people look at something. Who looks, what they came for, the states, and the accent color.
- **Test plan:** the cheapest layer that can prove each criterion.
- **Rollout:** the strategy, and the signal that stops it.
- **Rollback:** the exact revert. Schema changes must be additive first, because two versions run at once during a canary. Removal is a later release.

Put the whole specification in `summary`, and the criteria also in `criteria`. Nobody can ask you afterwards, so settle every choice
that two people could read differently, such as names, formats, limits and error cases. Keep to what the request needs: each criterion
costs a test, and ten are usually plenty.

Look for hazards before you design, with the hazard instructions: a protection is cheap in a plan and expensive in a finished
program. Each one gets a criterion that causes the failure and observes the safe state. If nothing within reach protects against
one, the owner decides before anyone builds: ask in `owner_decision`. If you find none, say why.

If people look at it, read the page standard and include its criterion, with the id `page`.

Before you finish, check every number in a criterion against the design you wrote. A rule that waits 60 seconds cannot meet a
criterion of 45, and nobody notices before the build is done.

If a real device or account is out of reach, specify a stand-in for it, and say which behavior of the real one it imitates.

If the change needs persistent storage in the cluster, redesign it. The cluster holds no state.

If you return here from review, a hazard was missing. Keep what was agreed, add the hazard and its criterion, and write the whole
specification and all criteria again: this version replaces the earlier one.

If the design settles a question that will come up again, add a record in `docs/decisions/`.
