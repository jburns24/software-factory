---
title: Principles
description: Flow, feedback and learning, each with the file that puts it into practice.
---

The factory follows the DevOps idea that speed and safety come from the same habits: small changes, fast signals, and
learning from what happens. Each principle below names where to see it, or says **Planned**.

## Flow: make changes small and easy to ship

| Practice | Here |
| --- | --- |
| Everything is code | Agents, workflow, checks and rules live in [one repository](https://github.com/jburns24/software-factory) and change only by pull request. |
| One way in | Every change goes through [the same stages](/software-factory/factory/workflow/), whoever asks for it. |
| Deploying is not releasing | **Planned:** a new version starts with a small share of traffic, and a failed one loses it again by itself. |
| Build once | **Planned:** the image that was tested is the image that ships. Nothing is rebuilt for production. |

## Feedback: find out early, from something you can trust

| Practice | Here |
| --- | --- |
| Checks decide, opinions advise | An agent's review can raise a concern. The gates are [checks and the owner](/software-factory/decisions/0005-deterministic-gates/): agents may merge most changes to this repository once every check is green, and the owner approves production. |
| Test the checks | We [broke the factory on purpose](/software-factory/learnings/2026-12-30-check-that-the-check-fails/) to see CI fail. |
| Test somewhere real | **Planned:** each change runs in a throwaway cluster with the same setup as production. |
| Watch from outside | **Planned:** monitoring runs outside the cluster, so it can report that the cluster is gone. |

## Learning: let experience change the system

| Practice | Here |
| --- | --- |
| Write down why | Each [decision](/software-factory/decisions/) records what was passed over, so a later reader can tell whether the reasons still hold. |
| Turn surprises into changes | Each [learning](/software-factory/learnings/) ends with what is different now. |
| Give trust in steps | [`autonomy.yaml`](https://github.com/jburns24/software-factory/blob/main/factory/autonomy.yaml) sets how much agents may do alone for each kind of change. Trust is raised one level at a time, by a reviewed change to that file. |
| Improve by measuring | **Planned:** agent instructions are tuned against fixed test cases, and a change stays only if the scores rise. |
