# 0008: Watch production from outside, with alert rules that are tested

- Status: Accepted
- Date: 2026-12-31

## Context

Nothing inside the cluster can report that the cluster, or the home connection, is gone. The same holds for scheduled jobs: GitHub
says nothing about a run that never started, and it stops schedules after 60 quiet days. Everything has to be free and
defined in this repository. The apps have too few visitors to measure reliability from real traffic.

## Decision

- Grafana Cloud probes each app from two places every five minutes. An app joins by having a
  `delivery/apps/<app>/monitoring.yaml`. A probe calls the page and, where there is one, the health address behind it.
- The objective is 99% of probes good over 14 days: 3 hours 22 minutes of allowed downtime, which is honest for one home
  connection. The free plan keeps metrics for 14 days, so the 28 days first planned cannot be measured.
- Alerts fire when the error budget burns too fast. The rules are ordinary Prometheus rules, tested in CI with
  `promtool` against made-up outages.
- Every scheduled workflow reports each success, and an alert fires when the reports stop. A test enforces this.
- Alerts go out by email. A scheduled job also copies them to GitHub issues, so that incidents enter the factory like other
  work.
- Terraform applies all of it on every merge. HCP Terraform stores the state.
- A drill raises a real alert on demand, so the whole path to the inbox can be proved without breaking an app.

## Rejected

- **Alerts made by Grafana's SLO feature:** less to write, but they cannot be tested before they are live. We use the feature
  only to show the remaining budget.
- **A Cloudflare Worker that turns alerts into issues:** faster than a scheduled copy, but it is one more service holding one more
  token that can write to this repository. The copy needs only GitHub's built-in token. Grafana Cloud does not yet offer
  the custom message format that would let it call GitHub directly.
- **Reading GitHub's public API from a probe to spot missing backups:** needs no token in the backup workflow, but GitHub allows 60
  such calls an hour per address, and the probes share theirs with all Grafana customers.
- **Paging when any one location fails:** trouble near a probe would wake people for nothing.
- **State in the backup bucket:** one account fewer, but without locking.

## Consequences

- An outage pages after 10 to 15 minutes. Faster probes would exceed the free quota.
- Five apps fit the quota. A sixth means probing less often.
- Email is only as loud as the owner's phone makes it. Grafana's phone app can be added without changing the rules.
- Issues can appear late, because GitHub delays scheduled runs.
- The public tunnel hostnames are still set by hand in Cloudflare. They come next, because a wrong change there takes every app
  offline, and now that would be noticed.
