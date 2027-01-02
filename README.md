# software-factory

A working software factory, defined as code and explained as it grows. Agents change Git, checks decide what may merge,
the cluster pulls what the owner approves, and production is watched from outside.

It runs a few small applications on a home Kubernetes cluster, using only free services.

## Layout

Each top-level folder has one reason to change. `delivery` uses `platform`, and neither knows about `factory`.

| Folder | Holds | Status |
| --- | --- | --- |
| [`factory/`](factory/factory.yaml) | Who does the work, in the [Open Factory Spec](https://github.com/warpdotdev/open-factory-spec) format | Running, started by hand |
| [`runtime/`](runtime/claude/README.md) | The program that moves a request through the definition, and how an agent vendor uses it | First version: from an issue to a tested and reviewed pull request |
| [`platform/`](platform) | What every application stands on: cluster, cloud settings, charts, policies | [Database backups](docs/runbooks/restore-a-database.md) and [outside monitoring](docs/runbooks/monitoring.md) built, waiting for credentials. [Golden path](platform/charts/web-service/README.md) and policies built and tested, and [releases pulled from Git](docs/runbooks/cluster.md) by Argo CD. [Cluster telemetry](docs/runbooks/telemetry.md) within a free budget. [Checks of the surroundings](docs/runbooks/live-only-problems.md) that a test cluster cannot imitate. Not yet in production |
| [`delivery/apps/`](delivery/apps) | One folder per application: how it is deployed, and which digest | Backup and monitoring settings. Deployment is planned |
| [`delivery/production/`](delivery/production) | Which commit production runs. Merging a change here changes production | Built and tested, not yet in production |
| [`examples/`](examples) | Applications that the factory built, tested like any other and not deployed to production | [Dinner clock](examples/dinner-clock/README.md), released in the test cluster only |
| [`tests/`](tests) | Checks on everything above, and a [test cluster](tests/harness/README.md) like production | Factory checks, releases of good and bad versions, a rebuild from nothing, and what telemetry arrives |
| [`docs/`](docs) | [Decisions](docs/decisions/README.md), [learnings](docs/learnings/README.md) and [runbooks](docs/runbooks), and later incidents | Decisions, learnings and runbooks |
| [`site/`](site) | The [teaching site](https://jburns24.github.io/software-factory/), built from `docs/`, `factory/` and this table | Published from `main` |

## Build something with it

Open an issue that says what you want, and start [the foreman](runtime/claude/foreman.md) on it.
[How to write a request](docs/runbooks/build-an-application.md), and what a repository needs so that the factory can test it.

## Change the factory

[Evaluate the factory](docs/runbooks/evaluate-the-factory.md) before and after you change an instruction.

| To add | Create |
| --- | --- |
| An agent | `factory/workers/<name>/worker.md` |
| A trigger | `factory/automations/<name>/automation.md` |
| A case to evaluate an agent on | `factory/benchmarks/<suite>/tasks/<name>.yaml` |
| A standard that agents follow | `factory/skills/<name>/SKILL.md`, and its path in the prompt that `runtime/factory.py` writes |
| A workflow step | A stage in `factory/factory.yaml` and `factory/stages/<name>.md` |

Then run the same checks as CI. You need [uv](https://docs.astral.sh/uv/).

```sh
uv run tests/factory/check_factory.py factory   # the definition
uv run pytest -q                                # the checks themselves
uv run ruff check . && uv run ruff format --check .
uv run actionlint && uv run zizmor --offline .github
```

To change the chart, the policies or the test cluster, also run
[the golden path tests](tests/harness/README.md#test-the-golden-path), for the collectors
[the telemetry tests](tests/harness/README.md#test-the-telemetry), and for the cluster's own components
[the rebuild test](tests/harness/README.md#test-a-rebuild).

CI also scans the history for secrets and home network details with [gitleaks](.gitleaks.toml).

## Teaching site

Merging to `main` publishes the site to GitHub Pages. To add to it, add a file. No list or menu needs an edit.

| To add | Create |
| --- | --- |
| A decision | `docs/decisions/NNNN-short-title.md`, from [the template](docs/decisions/template.md) |
| A learning | `docs/learnings/YYYY-MM-DD-short-title.md`, from [the template](docs/learnings/template.md) |
| An explanation | A page in `site/src/content/docs/`, and its name in the sidebar in `site/astro.config.mjs` |

The other pages are generated when the site is built, so change their source: `factory/`, or the layout table above.
You need Node 22.23 or newer.

```sh
cd site && npm ci --ignore-scripts
npm run dev                  # preview at http://localhost:4321/software-factory/
npm test && npm run build    # the same checks as CI
```

For the first time, turn Pages on: repository **Settings**, **Pages**, **Build and deployment**, **Source**, **GitHub Actions**.

## Branch rules

The rules for `main` are in [`.github/rulesets/main.json`](.github/rulesets/main.json), and
[decision 0005](docs/decisions/0005-deterministic-gates.md) explains them. GitHub does not read that file by itself.

For the first time, import it: repository **Settings**, **Rules**, **Rulesets**, **New ruleset**, **Import a ruleset**.
After changing it, apply it as a repository admin:

```sh
repo=repos/jburns24/software-factory
id=$(gh api $repo/rulesets --jq '.[] | select(.name == "main") | .id')
gh api -X PUT $repo/rulesets/$id --input .github/rulesets/main.json
```

## License

[MIT](LICENSE). Copy it, change it and build your own factory with it. The Open Factory Spec schemas in `tests/factory/`
are Warp's, under [their own MIT license](tests/factory/open-factory-spec-v0.2.0/LICENSE).
