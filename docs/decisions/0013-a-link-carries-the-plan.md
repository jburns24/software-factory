# 0013: A link carries the inputs, and examples stay out of production

- Status: Accepted
- Date: 2027-01-01

## Context

The first application that the factory built by itself, [the dinner clock](../../examples/dinner-clock/README.md), lets a
cook send a plan to someone else. The cluster keeps no state. A plan depends on when it is made: the same request a minute
later can give other times.

## Decision

- An application that shares something without storing it puts the inputs in the link. That includes the instants, with
  their offset, that fix the result: here when to eat, and the earliest start.
- The page and other programs get the result from the same API, so there is one implementation of it.
- Example applications live in `examples/`. They are tested like every application, and are not deployed to production.

## Rejected

- **Store the plan and share an ID:** the cluster has nowhere to keep it.
- **Put the result in the link:** two sources of truth, and a link could claim any result.
- **Leave out the earliest start:** whoever opens the link later would see other times.

## Consequences

- A link is long, and whoever has it can read everything in it. Nothing private belongs in it.
- A change to the rules changes what old links show.
- An application whose inputs do not fit in an address needs another way, and state somewhere outside the cluster.
