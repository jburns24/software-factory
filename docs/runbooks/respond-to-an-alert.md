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
