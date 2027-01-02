# The golden path chart

An application says what it is: a port, a health address, a route and a release strategy. The platform decides how it runs.
[`values.schema.json`](values.schema.json) is the contract, and Helm refuses anything outside it.

An application is a folder with these files. [The sample](../../../tests/golden_path/sample) is a complete one.

| File | Holds | Changed by |
| --- | --- | --- |
| `app.yaml` | Name, and how to build each component | People |
| `values.yaml` | The contract, for each component | People |
| `release.yaml` | The image digest and version of each component | Promotion only |
| `fixtures.yaml` | What a test has to invent, such as secrets or a throwaway database | People |

## Release strategies

| `strategy` | Use it when | What happens |
| --- | --- | --- |
| `canary` | Old and new can serve visitors side by side | Checked with no visitors, then with 20% and 50% of them, then everyone |
| `blueGreen` | They cannot, for example because sessions live in memory | Checked with no visitors, then everyone at once |

The release check asks only the new version, and compares errors and response times with what the application promises in
`releaseCheck`. A few visitors a day could never show a 5% error rate, so the check brings its own traffic. A version that fails
it, or never becomes ready, is withdrawn without anyone's help. The old version keeps running until the end, so this takes
seconds. Afterwards, revert the digest in Git, so that Git says what runs.

A canary catches faults that appear only after a while. Blue-green does not: after the switch, everyone is on the new version.

## Rules for an application

- `health.live` must not test the database. A slow database would otherwise restart every healthy process.
- Both versions run during a release. Database changes must work with both, so remove a column only in a later release.
- Read settings when the program starts. An image with production settings baked in cannot be the one that was tested.
- Run as a user other than root, and write only to `writablePaths`.
- A canary needs a route of its own. Give an API its own `paths` instead of calling it through another component: calls inside the
  cluster skip the shares and always reach the old version until the end.

## What an application needs

List each variable that holds an address which the component calls. Before every release, the cluster tries each one with the DNS and
the network that the new version gets. If one fails, the old version stays.

```yaml
env: { API_URL: "https://api.example.com" }
secrets: [shop-env]
needs:
  - { variable: API_URL }
  - { variable: DATABASE_URL, secret: shop-env }               # The Secret that holds it, if env does not.
  - { variable: DEVICE_URL, secret: shop-env, mayBeOff: true } # Its name must be found, but it need not answer.
```

A value is a URL, or a host and a port. The application's workflow fails on a name that it looked up and did not declare. Its own
components and the telemetry gateway need no entry. [What else is checked, and when](../../../docs/runbooks/live-only-problems.md).

## Telemetry

Requests, errors and response times of every route are measured without the application doing anything. For more, use an
OpenTelemetry SDK. It needs no settings: the chart gives every component a service name, version, environment and address.

- **Traces** say where time went. All requests are counted, then errors, slow requests and a tenth of the rest are kept.
- **Metrics** must have names that start with `app.`, such as `app.orders`. Others are dropped, because traces and the platform cover them.
  Never use an ID, a name or a URL as a label: each value is a series of its own.
- **Logs** go to the standard output, one line each, best as JSON with a `level`. Debug lines are dropped, and identical lines are
  joined. The platform removes what looks like a password or a token, but do not rely on it.

## What Argo CD must respect

Argo Rollouts edits two things that Git also holds. [`apps.yaml`](../../../delivery/production/apps.yaml) therefore has both settings:

- **Apply on the client side**, the default. A server-side apply replaces a Service's whole selector, and visitors then
  reach old and new versions at random.
- **Ignore the shares**: `ignoreDifferences` for `/spec/weighted/services` of `TraefikService`, with the sync option
  `RespectIgnoreDifferences=true`. Otherwise self-healing keeps resetting a canary to 0%.
