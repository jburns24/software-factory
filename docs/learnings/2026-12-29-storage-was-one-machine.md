# Shared storage was one machine in disguise

## What happened

The cluster offered storage that any workload could ask for by name. Behind that name was a disk in one node. When the
node died, the storage class and every workload that used it went with it. The workloads that kept nothing on disk were
not affected in the same way.

The mistake was easy to miss, because Kubernetes showed a cluster-wide service. Nothing in the manifests said that it
depended on one machine.

## Evidence

[Decision 0004](../decisions/0004-stateless-cluster.md) records the loss and what we considered afterwards.

## What changed

The cluster no longer keeps state. A design that needs a persistent volume is redesigned, and
[the spec stage](../../factory/stages/spec.md) tells the planner so. The cost is that data now lives in cloud services,
each of which needs its own backup.

For any shared service, ask which single machine can take it away.
