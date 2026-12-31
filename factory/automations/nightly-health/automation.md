---
displayName: Nightly production check
worker: sre
triggers:
  - provider: schedule
    event: cron_fired
    schedule: { cron: "7 13 * * *" }
---
Check SLOs, error budget, telemetry quota and backups. Open an issue only when something needs work.
