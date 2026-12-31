# 0007: Publish the teaching site from this repository to GitHub Pages

- Status: Accepted
- Date: 2026-12-30

## Context

The factory has to teach, and a description kept apart from the thing it describes goes stale. The site must be free, and
must stay up when the cluster is down, because that is when people read about failures. The first design put it on
Cloudflare Workers. The owner asked for GitHub Pages.

## Decision

- The site is in `site/`, built with [Astro Starlight](https://starlight.astro.build/) into plain files.
- GitHub Pages serves it at `https://jburns24.github.io/software-factory/`. A workflow publishes every merge to `main`.
- Decisions, learnings, the workflow, the agents and the list of what exists are generated from `docs/`, `factory/` and
  `README.md`. Only pages that explain how those fit together are written by hand.
- A pull request must build the site to merge. A broken link fails the build.

## Rejected

- **Cloudflare Workers:** just as free, and it would allow previews of each pull request. But it needs an API token stored
  as a secret and settings kept in a second place. Pages uses the identity that the workflow already has.
- **Hosting it in the cluster:** it would go down together with what it explains.
- **Copying records into the site by hand:** the copies would drift from the originals.
- **A branch that holds the built site:** a workflow would need write access to the repository.

## Consequences

- Publishing needs no secret.
- The owner has to turn Pages on once, by choosing **GitHub Actions** as the source in the repository settings.
- The site lives under `/software-factory/`, so links between pages need that prefix. A custom domain would remove it.
- There is no preview of a pull request. Run the site locally, as the README describes.
- Moving to another host means replacing one workflow and two settings, because the build is plain files.
