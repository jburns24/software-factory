# 0010: Let production follow one commit, named in Git

- Status: Accepted
- Date: 2026-12-31

## Context

The cluster pulls releases from Git after the owner approves each promotion ([0003](0003-cluster-pulls-releases.md)). Agents may
merge most changes here without the owner. If the cluster followed `main`, those merges would reach production unapproved.

A rebuilt cluster also needs the key that opens the secrets in Git. A copy in this public repository is not an option.

## Decision

- Argo CD follows one small folder on `main`, `delivery/production`. It names one commit, and everything else comes from that
  commit: controllers, policies, the chart and every application's release. A promotion is a pull request that changes that one line,
  and only the owner merges it.
- Argo CD runs without its web server and accounts. It manages itself like any other component.
- A script installs the sealing key with its controller, Argo CD and that folder. Argo CD does the rest. CI runs the same script on an empty cluster for
  every pull request, then edits things by hand and releases a good and a broken version.
- There is one sealing key. The owner makes it outside the cluster and keeps it in a password manager. The cluster gets a copy.
  The public certificate is in Git, so agents can seal secrets without cluster access.

## Rejected

- **Following `main`:** every merge is a release, and the owner would have to approve each merge.
- **A `production` branch moved by a workflow:** it needs more settings that Git cannot hold, and a promotion would not show in the
  history of `main`.
- **A commit per application:** the chart and the policies would run in combinations that no test has seen.
- **Sealed Secrets' own monthly keys:** each new key needs a new backup. A backup that depends on someone remembering it every
  month is one that is missing when needed.
- **A cloud key service, or an encrypted copy of the key in cloud storage:** another account and another key to keep safe, for
  something this small.

## Consequences

- What production ran at any time is in the history of one line. A rollback is a revert.
- A promotion takes everything merged before it. An urgent fix also releases what is waiting, unless it is reverted first.
- The owner's approval rests on who merges. Agents share the owner's GitHub identity, so this is a rule for them and not a lock.
- One key opens everything ever sealed. If it leaks, every secret has to be changed at its source.
- Applications are applied on the client side and components on the server side. [The test](../../tests/bootstrap/test_bootstrap.py)
  fails if applications change to the other.
