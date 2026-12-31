# 0003: Let the cluster pull approved releases from Git

- Status: Accepted
- Date: 2026-12-30

## Context

One workstation holds the cluster credentials. Every other agent runs in the cloud and has none.

## Decision

Argo CD runs in the cluster and pulls each release from this repository after the owner approves its promotion.
The workstation only bootstraps, repairs and rebuilds the cluster, and each write needs the owner's approval.

## Rejected

- **The workstation applies every release:** each deploy would wait for one PC to be awake, and nothing would correct drift.
- **CI pushes to the cluster:** the cluster would have to accept connections from outside, and CI would hold its credentials.

## Consequences

- Git is the record of what should run, and a revert is a rollback.
- A write to `main` can reach production, so the rules on `main` matter as much as cluster access.
- Only one worker may use the runner that has cluster access. `check_factory.py` enforces that.
- 2026-12-31: built and tested, see [0010](0010-production-follows-a-pinned-commit.md). Not yet in production.
