# 0005: Make checks and the owner the gates, and agent review advice

- Status: Accepted
- Date: 2026-12-30

## Context

All agents act through the owner's GitHub identity. GitHub cannot tell the builder from the reviewer or from the owner,
and it does not let an author approve their own pull request. A model also judges the stage transitions in the workflow.

## Decision

- `main` changes only by pull request, with green required checks on an up-to-date branch and every conversation resolved.
  Nobody can bypass this, the owner included.
- No approving review is required, because none could be given.
- Agent review is advice. It can open a conversation that must be resolved.
- The rules are code, in `.github/rulesets/main.json`. A test keeps the required checks in step with the CI jobs.

## Rejected

- **Requiring one approval:** it would block every pull request, or invite a bypass that makes the rule meaningless.
- **A separate machine account for agents:** it would let the owner approve formally. Worth revisiting before any change class merges by itself.
- **Terraform for these rules from the start:** its state store does not exist yet. Move them there when it does.

## Consequences

- On the day of this decision, the owner let agents merge in this repository. `autonomy.yaml` records it as `promote-gated`
  for docs, dependency and platform changes, limited to this repository. Production still needs the owner.
- GitHub does not enforce `autonomy.yaml`. An agent with write access could merge any green pull request, so `propose` is
  an instruction to agents and not a barrier.
- In an emergency, the owner disables the ruleset in the settings and enables it again.
- Editing the file does not change GitHub. See [the README](../../README.md#branch-rules) for how to apply it.
