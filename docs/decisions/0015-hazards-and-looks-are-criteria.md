# 0015: Plan for hazards and for looks, and verify both

- Status: Accepted
- Date: 2027-01-02

## Context

The factory built a program that controls a machine with heaters. Nothing turns them off if the computer next to the machine dies.
The reviewer noticed, as the last agent of the run, and could only write it down as advice. The web page of the same build works and
looks plain. In both cases no earlier agent had been asked to think about it, and the verifier proves only what is a criterion.

## Decision

- The planner looks for hazards before it designs, with [a method](../../factory/skills/hazards/SKILL.md) that asks what protects when
  the protecting part itself has failed.
- Each hazard names the criteria that prove its protection. If nothing within reach protects, the owner decides before the build.
  [`runtime/factory.py`](../../runtime/factory.py) refuses a plan that does neither, and a plan without hazards has to say why.
- A change that skips the plan must have no hazard.
- A hazard that the reviewer finds goes back to the plan, not to the builder. It becomes a criterion, and a new verifier proves it.
- Pages follow [one standard](../../factory/skills/page-design/SKILL.md) with a stylesheet that applications copy. What a program can
  measure, it measures. For the rest, the builder and the verifier look at screenshots.
- Both are `skills/` of the factory definition, so they belong to no agent vendor.

## Rejected

- **A safety agent of its own:** one more stage for every request, and it would come after the design, when a change is expensive.
- **A longer checklist for the reviewer:** it finds the hazard, but too late.
- **Let the program judge whether the hazards are complete:** it cannot. It can only insist on an answer.
- **A component library:** a dependency and a build step in every application, for pages that need thirty lines of their own.
- **A stylesheet loaded from one place:** a change there would alter every application without a test.

## Consequences

- Plans get longer, and a dangerous request costs more to build. A harmless one costs a sentence.
- A stand-in can imitate a protection that the real device lacks. The plan names a check that a person does once on the real device.
- Applications share a look until one has a reason not to. Copies of the stylesheet drift apart, which is accepted.
- "Looks good" stays a judgment of an agent. Evaluation sets have to show whether it is a reliable one.
