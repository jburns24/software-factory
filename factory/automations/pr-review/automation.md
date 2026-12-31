---
displayName: Review pull requests
worker: reviewer
triggers:
  - provider: github
    event: pull_request_ready_for_review
---
Review the pull request.
