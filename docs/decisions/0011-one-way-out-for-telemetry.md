# 0011: Send telemetry through one gateway that keeps to a budget

- Status: Accepted
- Date: 2026-12-31

## Context

[Outside monitoring](0008-outside-in-monitoring.md) says that an app is down, not why. For that we need metrics, logs and traces from
the cluster. Grafana Cloud's free plan takes 10,000 metric series, and 50 GB a month each of logs and traces. Above that it refuses data,
and the alerts that watch everything else would go blind too. The cluster cannot store anything itself
([0004](0004-stateless-cluster.md)). The old collectors sent everything, every 10 to 20 seconds.

## Decision

- An agent on each node only reads and forwards. One gateway holds every rule and the only credentials, so there is one place to
  look and one place where data leaves.
- Metrics pass by an allowlist, once a minute. Applications add their own under `app.`.
- Traefik counts the requests of every app, so apps without any instrumentation are covered.
- Requests are counted from all traces first and sampled afterwards, so rates stay true. Errors, slow requests and a tenth of the rest are kept.
- Traces have a hard limit in bytes per second, which adds up to 10 GB a month whatever happens.
- Logs drop debug lines and health checks, keep only warnings from the platform's own components, and join repeats. They have no hard limit.
  An alert pages when a month's volume would be gone within three days.
- The gateway removes what looks like a password or a token, as the last step.
- Without credentials the same collectors run and send nothing. One line and one sealed file switch the sending on.
- Tests run the production files in a cluster against a stand-in with a real Prometheus. The queries of all alerts and of the dashboard run there.

## Rejected

- **Grafana's own agent (Alloy) and its Kubernetes bundle:** quicker to a rich dashboard, but tied to one vendor, and its defaults
  collect far more than we use.
- **The OpenTelemetry operator or Helm chart:** another controller, or another layer of templates, for two small workloads.
- **Two gateways:** a trace must be judged in one place, so two need a third layer in front. Losing a minute of telemetry is acceptable.
- **Remembering on the node how far each log was read:** that is state. Lines written while an agent restarts are lost.
- **Dropping a share of all log lines:** the line that matters is as likely to go as any other.

## Consequences

- Something new is invisible until its name is on the list. That is the price of a bill of zero.
- One app in an error loop can use up the trace budget for errors of the others. Counts stay complete.
- A gateway restart loses what it held, up to about ten seconds of traces.
- Revisit the split if one gateway needs more than half a gigabyte of memory.
