# Settings kept as code still need someone to apply them

## What happened

The rules that protect `main` are a file in this repository. An agent tried to apply that file and was refused: the
agents' access to GitHub does not include these settings. Turning on GitHub Pages for this site met the same limit.

That limit is a good one. An agent that could change the branch rules could also switch off the checks that hold it.
But a file that describes a setting proves nothing about the setting itself.

## Evidence

- [The branch rules](../../.github/rulesets/main.json) and [how to apply them](../../README.md#branch-rules).
- [Decision 0007](../decisions/0007-github-pages.md), for the Pages setting.

## What changed

- The README gives the owner the exact steps, and [decision 0005](../decisions/0005-deterministic-gates.md) says plainly
  that editing the file does not change GitHub.
- A test keeps the rules file in step with the CI jobs. Nothing yet compares the file with what GitHub really enforces.
