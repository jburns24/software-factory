# The test cluster

Starts a cluster like production on your machine, releases an application to it, and deletes it again. It runs the Kubernetes
release, ingress controller, rollout controller, policies and chart that production gets from [`platform/`](../../platform).
You need Docker, Go, Git and [uv](https://docs.astral.sh/uv/). The first start builds Helm and k3d, which takes a few minutes.

```sh
harness="uv run tests/harness/harness.py"
$harness up tests/golden_path/sample           # prints a curl command that reaches the app
$harness kubectl get rollouts --all-namespaces
$harness down
```

Run `up` again to release what changed. An application with a `release.yaml` runs the released digest, and nothing is built.

## Start from any commit

| Option | Takes |
| --- | --- |
| `--ref <commit>` | The platform and the application's folder from that commit of this repository |
| `--source <checkout>` | The application's code from a local checkout, and builds it |
| `--source-ref <commit>` | The code from that commit. The build sees the files only, never the history |
| `--version <name>` | A name for this version. A new name is a release, even of the same code |
| `--k3s <image>` | Another Kubernetes release, to rehearse an upgrade |
| `--name <name>` | A cluster of its own, so that several can run side by side. Goes before `up` |

## Test the golden path

```sh
uv run pytest -m golden_path tests/golden_path                    # about three minutes
KEEP_CLUSTER=1 uv run pytest -m golden_path tests/golden_path     # then: harness.py --name golden-path kubectl ...
```

The tests release a good version, one that answers with errors, one that breaks after a while and one that never starts. Two
visitors keep asking for pages meanwhile, and the tests judge what those visitors saw.

## Find undeclared needs

Use the application, then run `$harness needs <folder>`. It fails if the application looked up a name that is not in its
[`needs`](../../platform/charts/web-service/README.md#what-an-application-needs).

## Test a rebuild

```sh
uv run pytest -m golden_path tests/bootstrap
```

This starts an empty cluster and installs production on it with [the script](../../platform/bootstrap/bootstrap.py) that the workstation
uses. A small Git server on this machine stands in for GitHub. The tests then change the cluster by hand, promote a good and a broken
version by commit, and take the sealing key away. The golden path tests above skip Argo CD, so that they stay quick.

## Test the telemetry

```sh
uv run pytest -m golden_path tests/telemetry                      # about four minutes
```

This runs the production collectors, sends them good and bad data, and judges what arrives at a stand-in for Grafana Cloud. The
stand-in keeps metrics in Prometheus, so the queries of the alerts and the dashboard run here too. With `KEEP_CLUSTER=1`, the cluster stays
and the next run starts faster. Delete the namespaces `telemetry` and `shop` in between.

## What differs from production

- Release checks last 15 seconds instead of 60, and deadlines are shorter. See `TEST_PLATFORM` in [harness.py](harness.py).
- The certificate is self-signed, and there is no Cloudflare in front. [What catches the difference](../../docs/runbooks/live-only-problems.md).
- The cluster's DNS logs every lookup.
- Images are built for this machine's processor. CI runs on arm64, as production does.

## In a Claude cloud session

Run `source tests/harness/machine/cloud-session.sh` first. The session's environment must allow `quay.io` and
`pkg-containers.githubusercontent.com`.
