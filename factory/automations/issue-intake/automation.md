---
displayName: Take in ready issues
stage: triage
triggers:
  - provider: github
    event: issue_labeled
    filter: { labels: { in: ["factory:ready", "incident"] } }
---
Take the labelled issue through the blueprint and report on the issue.
