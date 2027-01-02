# Decision records

One file per decision, named `NNNN-short-title.md` with the next free number. Copy [the template](template.md).

Records are history. Do not rewrite an accepted one when the decision changes: write a new one, and set the old
status to `Superseded by NNNN`. Adding what experience later proved right or wrong, with a date, is welcome.

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-public-factory-repository.md) | Keep the factory in its own public repository | Accepted |
| [0002](0002-open-factory-spec.md) | Define the factory with the Open Factory Spec, pinned and checked in CI | Accepted |
| [0003](0003-cluster-pulls-releases.md) | Let the cluster pull approved releases from Git | Accepted |
| [0004](0004-stateless-cluster.md) | Keep no state in the cluster | Accepted |
| [0005](0005-deterministic-gates.md) | Make checks and the owner the gates, and agent review advice | Accepted |
| [0006](0006-verified-database-backups.md) | Back up databases nightly to locked storage, and restore every copy | Accepted |
| [0007](0007-github-pages.md) | Publish the teaching site from this repository to GitHub Pages | Accepted |
| [0008](0008-outside-in-monitoring.md) | Watch production from outside, with alert rules that are tested | Accepted |
| [0009](0009-golden-path.md) | Give every application one path to production, and test the path itself | Accepted |
| [0010](0010-production-follows-a-pinned-commit.md) | Let production follow one commit, named in Git | Accepted |
| [0011](0011-one-way-out-for-telemetry.md) | Send telemetry through one gateway that keeps to a budget | Accepted |
| [0012](0012-a-program-moves-the-work.md) | Let a program move the work, and agents do it | Accepted |
| [0013](0013-a-link-carries-the-plan.md) | Share without storing, by putting the inputs in the link | Accepted |
| [0014](0014-check-the-surroundings.md) | Let an application declare what it needs, and check that where it runs | Accepted |
| [0015](0015-hazards-and-looks-are-criteria.md) | Plan for hazards and for looks, and verify both | Accepted |
| [0016](0016-evaluate-agents-on-known-answers.md) | Evaluate each agent alone, on cases with known answers | Accepted |
