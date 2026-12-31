# 0004: Keep no state in the cluster

- Status: Accepted
- Date: 2026-12-30

## Context

The node that served the cluster's shared storage died. The storage class and the workloads that used it went with it.

## Decision

Everything in the cluster is stateless, or keeps its state in a cloud service. The cluster offers no persistent storage.

## Rejected

- **Replacing the storage node:** the same single point of failure again.
- **Replicated storage across the remaining nodes:** two small nodes have neither the disk nor the quorum for it.

## Consequences

- Any node, or the whole cluster, can be rebuilt from Git.
- Backups are a question for each cloud service, and have to be arranged there.
- Software that needs a local disk to be useful does not run here.
