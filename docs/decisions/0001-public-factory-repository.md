# 0001: Keep the factory in its own public repository

- Status: Accepted
- Date: 2026-12-30

## Context

The factory has to run on free services and serve as a model for others. On GitHub Free, unlimited Actions minutes,
rulesets and approval-gated environments come only with public repositories. The existing infrastructure repository
holds details of a home network.

## Decision

The factory lives in this public repository. The infrastructure repository stays private.

## Rejected

- **Everything in the private repository:** no enforced branch rules or approval gates, and nobody could learn from it.
- **Making the existing repository public:** its history contains private details, and history is hard to clean.

## Consequences

- Everything pushed here is published, including branches and history. CI scans all of it for credentials, private
  addresses, hardware addresses and private network names. The scan runs after the push, so it limits a mistake but does not prevent it.
- The scan matches shapes. It cannot recognize a person's name or a device name, so review still matters.
