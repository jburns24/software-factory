# Spec

Turn the request into something a builder can finish and a verifier can prove. One page is usually enough.

Write these sections:

- **Outcome:** what is different for the user or operator afterwards.
- **Out of scope:** what a reader might expect but will not get.
- **Acceptance criteria:** numbered. Each one names an observation that a machine can make, such as a response, an exit code or a metric.
- **Test plan:** the cheapest layer that can prove each criterion.
- **Rollout:** the strategy, and the signal that stops it.
- **Rollback:** the exact revert. Schema changes must be additive first, because two versions run at once during a canary. Removal is a later release.

Put the whole specification in `summary`, and the criteria also in `criteria`. Nobody can ask you afterwards, so settle every choice
that two people could read differently, such as names, formats, limits and error cases. Keep to what the request needs: each criterion
costs a test, and ten are usually plenty.

Before you finish, check every number in a criterion against the design you wrote. A rule that waits 60 seconds cannot meet a
criterion of 45, and nobody notices before the build is done.

If a real device or account is out of reach, specify a stand-in for it, and say which behavior of the real one it imitates.

If the change needs persistent storage in the cluster, redesign it. The cluster holds no state.

If the design settles a question that will come up again, add a record in `docs/decisions/`.
