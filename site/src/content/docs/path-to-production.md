---
title: Path to production
description: How a change will travel from request to full traffic, and back if it fails.
---

:::caution[Planned]
Pull requests, checks and merging on green work today, for this repository. Nothing here releases an application yet.
:::

1. **Request.** An issue is labelled as ready. An agent classifies it by kind and risk.
2. **Change.** An agent writes a failing test, makes it pass and opens a pull request.
3. **Check.** The cheapest checks run first: lint and types, then unit tests, then policy and image scans, then browser
   tests in a throwaway cluster.
4. **Build once.** Merging builds one image. Its digest, a fingerprint of the exact content, follows it from here on.
5. **Approve.** The owner merges a pull request that changes one line: the commit that production runs. The cluster fetches the rest
   [by itself](/software-factory/decisions/0010-production-follows-a-pinned-commit/).
6. **Canary.** The cluster sends the new version a small share of traffic and tests it. A home cluster has few visitors, so
   each step also generates its own traffic. Otherwise a fault that hits one request in twenty could go unseen.
7. **Finish or go back.** A good version gets all traffic. A bad one loses its share at once, because the old version never
   left. A pull request then reverts the digest, so that Git matches the cluster.

## What this asks of an application

- **Settings are read at start-up.** If they are built into the image, the image that was tested cannot be the one that ships.
- **Two versions can run at once.** Database changes add first. Removal comes in a later release.
- **It says when it is healthy.** Without a health check, nothing can stop a bad release.

Not every application fits a canary. One that keeps live sessions in memory needs a full switch between versions
(blue-green), at a moment when nobody is using it.
