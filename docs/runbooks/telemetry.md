# Send the cluster's telemetry, and change what is sent

Collectors in the cluster send metrics, logs and traces to Grafana Cloud, and keep to its free plan.
[Decision 0011](../decisions/0011-one-way-out-for-telemetry.md) has the reasons. Everything is in
[`platform/cluster/telemetry/`](../../platform/cluster/telemetry).

| Part | Runs | Does |
| --- | --- | --- |
| Agent | On every node | Reads container logs, and what the node and its containers use |
| Gateway | Once | Takes data from the agents and the applications, asks Kubernetes, Traefik and Argo, filters, and sends |

[`gateway-config.yaml`](../../platform/cluster/telemetry/gateway-config.yaml) starts with the budget and holds every rule.

## Switch it on

Until then the collectors run and send nothing. You need the Grafana Cloud stack from
[the monitoring runbook](monitoring.md#set-up) and the certificate from [the cluster runbook](cluster.md#install).

1. In the stack, open **Connections**, **Add new connection**, **OpenTelemetry**, **Configure**. Generate a token of its own for the
   cluster, so that it can be replaced alone. The page also shows the endpoint, which ends in `/otlp`, and the instance ID.
2. Write them to `~/grafana.env`, outside the repository:

   ```
   OTLP_ENDPOINT=https://...grafana.net/otlp
   OTLP_USER=<instance ID>
   OTLP_TOKEN=<token>
   ```

3. Seal them, and delete the file:

   ```sh
   kubectl create secret generic grafana-cloud-1 --namespace telemetry --dry-run=client -o yaml --from-env-file ~/grafana.env |
     (cd tests/harness/tools && go tool kubeseal --cert ../../../platform/cluster/sealed-secrets/sealing-cert.pem --format yaml) \
     > platform/cluster/telemetry/export/grafana-cloud.yaml
   rm ~/grafana.env
   ```

4. Add this line to [`kustomization.yaml`](../../platform/cluster/telemetry/kustomization.yaml):

   ```yaml
   components: [export]
   ```

5. Merge, and [promote](cluster.md#promote). Within a few minutes the dashboard **Production** in Grafana fills up.
6. After a week, compare the last row of the dashboard with **Usage** in the Grafana Cloud portal. They should tell the same story.

## Replace the token

Do steps 1 to 3 again with the next name, `grafana-cloud-2`, and put that name in
[`export/kustomization.yaml`](../../platform/cluster/telemetry/export/kustomization.yaml). The new name makes the gateway restart, and it
waits until the secret is unsealed. Delete the old token in Grafana when data arrives again.

## See something new

- **A metric:** add its name to `filter/platform_metrics`. An application needs no change here if the name starts with `app.`.
- **A component with Prometheus metrics:** add its label and port to the scrape rule, and its namespace to the list.
- **More of the traces:** change the policies. The three limits must stay below 3,858 bytes a second together, which is 10 GB in 30 days.

Then use it in a rule or in [the dashboard](../../platform/monitoring/dashboards/production.yaml), and run
[the telemetry tests](../../tests/harness/README.md#test-the-telemetry). They fail if a query finds nothing.

## Nothing arrives

1. `kubectl -n telemetry get pods`. A gateway in `CreateContainerConfigError` waits for its secret:
   `kubectl -n telemetry describe sealedsecret`.
2. `kubectl -n telemetry logs deploy/gateway`. It logs warnings only, so an empty log is a good sign.
3. Is one app missing? It must be on the golden path, because the network policy admits no others, and its SDK must use HTTP.
