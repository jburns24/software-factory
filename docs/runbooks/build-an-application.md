# Build an application with the factory

## Hand it a request

Open an issue in the repository that should change, and say what you want in your own words. Then start
[the foreman](../../runtime/claude/foreman.md) on that issue. Every stage reports on the issue.

A good request says who uses the thing and for what, what it has to work with, and what would make it useless. It does not have to
say how to build it. The factory fills gaps with ordinary choices and names them in the specification.

If the thing can do harm, say what worries you and who is nearby. The factory looks for [hazards](../../factory/skills/hazards/SKILL.md)
itself, and asks you before it builds if nothing protects against one. Say so too if a page has to look a certain way. Otherwise it
follows [the page standard](../../factory/skills/page-design/SKILL.md).

Keep private details out of a request in a public repository. Put the request in the application's own private repository instead.

Expect a few hours for a small application, and nothing for you to do until the end unless the factory asks. Most of the time goes
to checks: each round takes them about ten minutes, and there are at most three rounds.

## What an application repository needs

The factory tests any repository that has these files. The program itself can use any language and layout.

| File | Holds |
| --- | --- |
| `check` | An executable that runs every test and linter of the application, and exits with an error if one fails. Works on any machine |
| `.github/workflows/check.yml` | The call to the shared workflow below |
| `README.md` | What it does, and how to run and check it |
| `deploy/` | Only for what runs in the cluster: see the next section |

```yaml
name: check
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  application:
    # Use the newest commit of the factory's main branch.
    uses: jburns24/software-factory/.github/workflows/app.yml@<full commit SHA>
```

[The workflow](../../.github/workflows/app.yml) runs `./check` on arm64, which is what production runs on. It installs Go if there
is a `go.mod`, and Node if there is a `.node-version`. An application in a folder of this repository calls the workflow
as `./.github/workflows/app.yml` and passes its folder as `path`, as [app-test.yml](../../.github/workflows/app-test.yml) does.

## An application in the cluster

Follow [the golden path](../../platform/charts/web-service/README.md). The cluster keeps no state. The same workflow then releases the
application to a cluster like production, releases it again to go through its release strategy, and uses it as a visitor.

| File | Holds |
| --- | --- |
| `deploy/app.yaml` | The name, `source: ..`, and the build context and Dockerfile of each component |
| `deploy/values.yaml` | Port, health address, route, release strategy and resources |
| `deploy/fixtures.yaml` | What a test has to invent, such as secrets. Optional |
| `deploy/acceptance` | An executable that uses the running application at `$APP_URL` and exits with an error if it misbehaves. The certificate is self-signed. With several host names, it is the first one by alphabet, and the others answer on the same port |

[The smallest application](../../tests/application) shows all of them. Use a host name under `example.com` while the repository is public.

Only the second of the two releases goes through the release strategy, because a first release has no old version to protect. A
criterion about the release check is therefore about the second one.

Anything outside the cluster that the application talks to, such as an identity provider or a device, needs a stand-in that the test
can start. Real credentials are never in a repository or a test. List the variable that holds its address in
[`needs`](../../platform/charts/web-service/README.md#what-an-application-needs). The workflow fails if the application
looks up a name that is not listed, and production tries the real address before each release.

## A program outside the cluster

Leave `deploy/` out. Let `check` also build the program for the processor it will run on, and run that build under emulation if it
can. Put the installation in a script that a person starts. The factory never connects to the device.

## What is not automatic yet

- Releases to production. The run ends with a merged or a ready pull request.
- Picking up a new issue. Somebody has to start the foreman.
