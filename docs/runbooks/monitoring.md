# Set up and change the outside monitoring

Grafana Cloud calls every public app from Ohio and Oregon every five minutes, and sends an email when an app is down.
Everything is in [`platform/monitoring/`](../../platform/monitoring), and every merge to `main` applies it.
[Decision 0008](../decisions/0008-outside-in-monitoring.md) has the reasons. For an alert, see
[Respond to an alert](respond-to-an-alert.md). What the cluster itself reports is in [the runbook for telemetry](telemetry.md).

## Set up

Both services are free and need no card. Values go straight into GitHub. Never paste them into a chat, an issue or a file.

1. **HCP Terraform** stores the state. Sign up at <https://app.terraform.io/public/signup/account> and create an
   organization. Then open **User settings**, **Tokens**, and create an API token.
2. **Grafana Cloud.** Sign up at <https://grafana.com/auth/sign-up/create-user>. You get a stack, reached at
   `https://<stack>.grafana.net`. Make three tokens:
   - **For Terraform.** At <https://grafana.com>, open your organization, **Security**, **Access Policies**, and create a
     policy for the whole organization. Give it `accesspolicies:read`, `accesspolicies:write`, `accesspolicies:delete`,
     `stacks:read` and `stack-service-accounts:write`. Add a token to it.
   - **For heartbeats.** In the stack, open **Connections**, **Add new connection**, **OpenTelemetry**, **Configure**.
     Generate a token there. The page also shows the endpoint, which ends in `/otlp`, and the instance ID.
   - **For incident issues.** In the stack, open **Administration**, **Users and access**, **Service accounts**. Add one with
     the role **Viewer**, and add a token to it.
3. **GitHub.** In the repository's settings, under **Environments**, open `monitoring`, or create it. Under **Deployment
   branches and tags**, allow only `main`. Then add:

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `TF_API_TOKEN` | The HCP Terraform token |
| Secret | `GRAFANA_CLOUD_TOKEN` | The token for Terraform |
| Secret | `OTLP_TOKEN` | The token for heartbeats |
| Secret | `GRAFANA_VIEWER_TOKEN` | The token for incident issues |
| Secret | `ALERT_EMAIL` | Where alerts go |
| Variable | `TF_CLOUD_ORGANIZATION` | The name of the HCP Terraform organization |
| Variable | `GRAFANA_STACK` | The part before `.grafana.net` |
| Variable | `OTLP_ENDPOINT` | The endpoint that ends in `/otlp` |
| Variable | `OTLP_USER` | The instance ID |

Finish with a drill.

## Prove that an outage reaches you

In the Actions tab, run **monitoring** with **drill** ticked. It adds a probe of an address that cannot answer, waits for the
alert, and removes the probe again. Expect a green run and an email. If the copy to GitHub happens to run meanwhile, an issue opens too, and later closes by
itself.
Repeat it after changing how alerts are sent.

## Add an app

Create `delivery/apps/<app>/monitoring.yaml` with its address and the paths that must answer 200. Include one that goes through
the backend. Add the app to the list in
[`monitoring.tftest.hcl`](../../platform/monitoring/terraform/tests/monitoring.tftest.hcl). The plan fails if the probes would
no longer fit the free plan.

## Watch a scheduled workflow

End the workflow with `heartbeat.py <workflow file name>`, and add a rule for it to
[`rules.yaml`](../../platform/monitoring/rules.yaml). A test fails if you forget.

## Check a change

You need docker, and Terraform 1.17.

```sh
MONITORING_INTEGRATION=1 uv run pytest -q platform/monitoring   # alert rules against made-up outages
MONITORING_LIVE=1 uv run pytest -q platform/monitoring          # does every probed address answer?
cd platform/monitoring/terraform && terraform init -backend=false && terraform test
```
