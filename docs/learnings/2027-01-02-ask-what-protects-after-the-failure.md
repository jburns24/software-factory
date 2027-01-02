# Ask what protects you once the protecting part has failed

## What happened

The plan for a program that controls a machine with heaters took safety seriously: limits, and heaters off after every error. All of
it lives in the program. If its computer loses power, or the cable falls out, the machine keeps heating and nobody is left to stop
it. Every criterion passed. The last reviewer saw the gap, and assumed that the machine has no protection of its own.

We then gave the same request to a new planner, with one more instruction: for each failure, ask what makes it safe now and whether
that thing is still working. It read the published source of the machine's firmware and found a timeout that is off by default. Its plan turns
the timeout on before any heat, and kills the program in a test to see the heaters go off. It also refuses to heat until a person
has tried the timeout once on the real machine.

In the same way, a builder that got a page standard turned the plain page of that build into one that shows the answer first. No one
had told the first builder that looks matter.

## Evidence

The build lives in private repositories, so its requests cannot be linked. Both trials used copies, with one agent each, so they show
that the instructions can work and not how often.

## What changed

- [Hazards](../../factory/skills/hazards/SKILL.md) are part of every plan, and [pages have a standard](../../factory/skills/page-design/SKILL.md).
  [Decision 0015](../decisions/0015-hazards-and-looks-are-criteria.md) says how they are enforced.
- Still open: neither has gone through a whole run yet.
