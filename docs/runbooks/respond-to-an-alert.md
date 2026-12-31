# Respond to an alert

Alerts arrive by email. Within about 15 minutes, or longer when GitHub is busy, each also becomes an issue labelled
`incident`. When the alert ends, the issue gets the label `recovered` and stays open until the cause and what we learned
are written down.

## An app is down

Probes from both locations have failed for about ten minutes.

1. Open the app yourself. If it works, open **Testing & synthetics** in Grafana and read the probe's log.
2. Are all apps down? Then it is the home connection, the tunnel or the cluster, not the app. Check
   <https://www.cloudflarestatus.com> next.
3. Is it only one? Look at what was released last. If the outage began with a release, go back to the previous version
   first and find the cause later.
4. If the page loads and only `/api/health` fails, the fault is behind the frontend: the backend or its database. Supabase
   pauses a free project after a week without use.

## An app keeps failing

Short failures, too brief to page, will use up the error budget. In Grafana, open the app's objective and look for a rhythm.
Failures at regular times point to a scheduled job, and failures under load to a limit, such as database connections.

## Probes went silent

Grafana has stopped calling the app, so an outage would go unseen.

- **The app was removed on purpose:** ignore it. The alert ends within a day.
- **Every app is silent:** the monthly quota is probably used up. Check usage in the Grafana Cloud portal, and raise `minutes` in
  [`probes.tf`](../../platform/monitoring/terraform/probes.tf).

## A scheduled job is missing

A workflow has not reported a success in time. Open it in the Actions tab.

| You see | Do this |
| --- | --- |
| A failed run | Read its log. For backups, see [When the nightly backup fails](restore-a-database.md#when-the-nightly-backup-fails) |
| No recent run, and a notice that the workflow is disabled | GitHub does this after 60 days without a commit. Enable it, and run it once |
| Green runs | The heartbeat does not arrive. Look for a warning in that job, and check `OTLP_TOKEN` |

## Grafana cannot evaluate a rule

The query in [`rules.yaml`](../../platform/monitoring/rules.yaml) failed, or Grafana has a fault of its own. Check
<https://status.grafana.com>, then run the rule's query under **Explore**.

## The cluster is silent

The collectors have sent nothing for ten minutes. If apps are down too, start [there](#an-app-is-down). If not, only the reporting
is broken: look at `kubectl -n telemetry get pods` and the gateway's log. [The runbook for telemetry](telemetry.md) has the usual reasons.

## A node is not ready

The dashboard **Production** shows which one. Check its power and network first. Nothing on it needs saving, because the cluster holds
no data: a node that does not come back can be installed again. Until then, look at the memory of the other one.

## A disk is filling

`kubectl describe node <name>` lists what Kubernetes has noticed. Old images are the usual cause, and Kubernetes deletes those by
itself at 85%. If the disk keeps filling, something writes: compare `du -xsh /var/lib/rancher /var/log` with a healthy node.

## A container keeps restarting

Search its log in Grafana for the last lines before a restart, and look for a Kubernetes event with `BackOff` or `OOMKilling`. If it
began with a release, go back to the previous version first.

## A release was withdrawn

Visitors are safe: they have the previous version. Git still names the bad one, so revert the promotion. Then find the reason in the
log of the release check, `kubectl -n <namespace> get analysisruns`, and in the new version's traces.

## The cluster does not match Git

`kubectl -n argocd describe application <name>` shows the last error. A common one is a manifest that a policy refuses. Do not repair by
hand: Argo CD reverts it. See [the cluster runbook](cluster.md#see-what-is-going-on).

## Telemetry nears a limit

Open the bottom of the dashboard **Production**, then find who sends most:

| Limit | Query |
| --- | --- |
| Series | `topk(10, count by (__name__, job) ({__name__!=""}))` |
| Logs | In Explore, logs: `topk(10, sum by (service_name) (bytes_over_time({service_name=~".+"}[1h])))` |
| Traces | They have a fixed limit. Above it, look for a second sender |

Repair the source if it is a fault, such as an error in a loop. Otherwise drop it in
[`gateway-config.yaml`](../../platform/cluster/telemetry/gateway-config.yaml), and [promote](cluster.md#promote).

## Telemetry is lost

The gateway's log says why. `401` means that the token has expired or was deleted: [make a new one](telemetry.md#replace-the-token). `429`
means that a limit is reached: see [above](#telemetry-nears-a-limit). Anything else is likely Grafana's, so check <https://status.grafana.com>.
