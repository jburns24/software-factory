---
displayName: Weekly improvement
worker: improver
triggers:
  - provider: schedule
    event: cron_fired
    schedule: { cron: "23 16 * * 1" }
---
Compare this week to last week and propose at most one factory change.
