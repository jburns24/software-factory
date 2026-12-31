# Spec

Turn the request into something a builder can finish and a verifier can prove. One page is usually enough.

Write these sections:

- **Outcome:** what is different for the user or operator afterwards.
- **Out of scope:** what a reader might expect but will not get.
- **Acceptance criteria:** numbered. Each one names an observation that a machine can make, such as a response, an exit code or a metric.
- **Test plan:** the cheapest layer that can prove each criterion.
- **Rollout:** the strategy, and the signal that stops it.
- **Rollback:** the exact revert. Schema changes must be additive first, because two versions run at once during a canary. Removal is a later release.

If the change needs persistent storage in the cluster, redesign it. The cluster holds no state.

If the design settles a question that will come up again, add a record in `docs/decisions/`.
