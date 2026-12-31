---
displayName: Watch releases
worker: releaser
triggers:
  - provider: github
    event: release_published
---
Follow this release to full traffic or rollback.
