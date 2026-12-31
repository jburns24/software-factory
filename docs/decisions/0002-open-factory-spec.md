# 0002: Define the factory with the Open Factory Spec, pinned and checked in CI

- Status: Accepted
- Date: 2026-12-30

## Context

The [Open Factory Spec](https://github.com/warpdotdev/open-factory-spec) is a file format for workers, stages, gates,
automations and scorers. It is new and still changing: v0.1 and v0.2.0 appeared within weeks of each other.
It publishes JSON Schemas, and it also states rules that a schema cannot express, such as "every stage names a real worker".

## Decision

- `factory/` follows v0.2.0, read at commit `131a6e0`. The schemas are copied into `tests/factory/`.
- `tests/factory/check_factory.py` checks the schemas, the spec's cross-file rules and our own rules. CI requires it.
- What the spec does not cover goes under `x-homelab` keys, which it allows.
- Autonomy per change class lives in `factory/autonomy.yaml`.

## Rejected

- **Schemas alone:** a stage pointing at a worker that does not exist would pass and fail at run time.
- **Fetching the schemas in CI:** an upstream change could break or loosen our checks without a commit here.
- **Our own format:** nobody else could read it with their tools.

## Consequences

- Moving to a new version is a deliberate pull request.
- The checker does not resolve shared components (`extends`, `imports/`), so it rejects them. Add support with the first use.
- `autonomy.yaml` sits in the factory folder but is not a spec file. The checker allows it by name.
- Drop our checker if the spec project ships an official one that covers the same rules.
