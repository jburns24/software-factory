# 0012: Let a program move the work, and agents do it

- Status: Accepted
- Date: 2027-01-01

## Context

The factory was defined but nothing ran it. The obvious runtime is one agent that reads the blueprint and plays every role.
Such an agent reviews its own work, and its word is the only evidence that a stage was done.

## Decision

- A small program, [`runtime/factory.py`](../../runtime/factory.py), holds the rules. It gives an agent its instructions, and accepts
  the result only if the blueprint allows the move and GitHub confirms the evidence.
- Each stage gets a new agent that sees the request and the earlier results. The verifier and the reviewer do not see the builder's
  summary.
- A verdict counts for one commit. If the pull request changes afterwards, the verdict no longer counts.
- The comments on the issue are the only state.
- Agents merge through the program, which reads `autonomy.yaml`. It never merges a change to production, to `autonomy.yaml` or to the
  branch rules.
- Every application, in any repository, is tested by one shared workflow.

## Rejected

- **One agent for everything:** cheaper, but nobody would contradict it.
- **Agents in GitHub Actions:** they would need a long-lived token of the owner in a public repository.
- **A database or files for the state:** one more thing to lose, and the owner could not read it in passing.
- **A workflow engine in the cluster:** the cluster is what the factory changes, so the factory must work without it.

## Consequences

- The program cannot tell whether evidence is true, only whether it exists and is about the right commit. All agents share the
  owner's GitHub identity, so a session that ignores the program could still merge. The branch rules are the last barrier.
- Every stage starts without the knowledge of the one before, which costs time and tokens.
- Everything in an issue of a public repository is public, so the program refuses results with private details by shape. It cannot
  recognize a name.
