# Catch problems that only exist in production

The [test cluster](../../tests/harness/README.md) has no home network, no Cloudflare and invented secrets. Whatever depends on those
passes every test and fails on release day. Each kind is caught as early as it can be seen.

## Before the release, on the pull request

| What goes wrong | What catches it |
| --- | --- |
| The application calls something that nobody declared | The application workflow reads the DNS log of the test cluster, and fails on a name that is not in `needs` |
| A public address that the application calls does not exist | `before-release`. The cluster asks public DNS, and so does GitHub |
| No public route to the new host name, or the tunnel does not trust the ingress controller | `before-release` asks the address. Before the first release, 404 is the right answer |
| The image is private, missing, or built for the wrong processor | `before-release` pulls it as a node would |
| A test invented a secret, or a key in it, that nobody sealed | A required test compares `fixtures.yaml` with `secrets.yaml` |

`before-release` is part of [surroundings.yml](../../.github/workflows/surroundings.yml), runs when `delivery/` changes, and is not
required: it also fails when something outside is down. Read it before you merge a promotion.

## In the cluster, before the new version starts

Some things can only be seen from there: names and addresses in secrets, the home network, a firewall. An application lists the
variables that hold such addresses in [`needs`](../../platform/charts/web-service/README.md#what-an-application-needs). A job
then tries each one with the DNS and the network of the new version. If one fails, the old version stays, and a first
release does not start.

```sh
kubectl -n argocd get application <app>      # the sync failed
kubectl -n <app> logs job/needs              # which variable, and why
```

| The job says | Do this |
| --- | --- |
| The cluster cannot find this name | The cluster does not know names of the home network, although its nodes may. Use an address that does not change, or a public name |
| Its certificate is not valid | Use the name that is in the certificate |
| It was found, but does not answer, or refuses | Start it, or correct the port. For a device that is often off, set `mayBeOff` |

Argo CD repeats the failed promotion for about five minutes. If the trouble is gone by then, the release goes on. A correction that you
promote meanwhile starts after that.

## Right after the release

`after-release` visits every page of every released application for a quarter of an hour after a promotion, from outside. It fails if the
last rounds were not good, and GitHub sends an email. It finds what needs the whole way at once: a tunnel that points to the port
without HTTPS, a page that answers differently in public, a release that never arrived. It cannot tell the old version from
the new one. A version that was withdrawn raises [an alert](respond-to-an-alert.md) instead.

After that, [the outside monitoring](monitoring.md) takes over.

## What still needs a person

- **Signing in.** The identity provider must know the public address. Sign in once after the first release.
- **Large uploads.** Cloudflare refuses a request above 100 MB on the free plan.
- **A real device.** Reaching it is checked. Whether it does the right thing is not.

## Give an application a public address

Do this before the promotion, so that `before-release` can check it. In the Cloudflare dashboard, add a public host name to the tunnel:

| Field | Value |
| --- | --- |
| Service | The HTTPS port of the ingress controller |
| Origin Server Name | The same host name. Without it, every page answers 502 |
