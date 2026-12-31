# 0009: Give every application one path to production, and test the path itself

- Status: Accepted
- Date: 2026-12-31

## Context

Each application had its own manifests, copied and changed by hand. Releases replaced the running version without a check.
Production is two small nodes with little free disk, and the applications have few visitors, so real traffic cannot
judge a release.

## Decision

- One Helm chart, [`web-service`](../../platform/charts/web-service/README.md), runs every web application. A schema is the
  contract between them. An application picks a release strategy by name: `canary` or `blueGreen`.
- Argo Rollouts moves the visitors through Traefik. A k6 job judges the new version before it gets any visitor and at every step.
- The rules for the cluster are Kubernetes' own `ValidatingAdmissionPolicy` and Pod Security, in `platform/policies`.
- [A k3d cluster](../../tests/harness/README.md) with the same Kubernetes release, controllers, policies and chart is the staging
  environment. It exists only during a test. Images are tested by digest.
- CI releases broken versions on purpose, on every pull request, and judges by what visitors saw.

## Rejected

- **Kyverno for the policies**, as first planned: it is one more controller to run or one more tool in CI. The built-in policies
  need neither, and the test cluster and production enforce the same files.
- **A permanent staging environment:** it would take disk from production, drift from it, and could not start from an old commit.
- **Waiting for real traffic to judge a canary:** a handful of visitors a day cannot show a 5% error rate.
- **Server-side apply for applications:** it overwrites what Argo Rollouts adds to a Service. See
  [the learning](../learnings/2026-12-31-test-the-release-as-a-visitor.md).

## Consequences

- A new application is a folder with a few short files, and gets safe releases, probes and telemetry with them.
- A fault in the chart reaches every application, so chart changes run the whole release test.
- The release check knows only the addresses it is given. Faults elsewhere still need the application's own tests.
- Production needs the planned Kubernetes upgrade first. The chart uses the routing syntax of Traefik 3.
