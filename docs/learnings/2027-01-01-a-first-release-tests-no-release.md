# A first release does not test how you release

## What happened

Every application is released to a cluster like production before anyone merges it. The test was green, and it looked like proof
that the gradual release works too. It was not: a first release has no old version to protect, so Argo Rollouts skips the
gradual steps and the checks in between. The workflow started a new cluster each time, so every release in it was a first one.

The agent that verifies a change found this on the factory's first own build. Its criterion said that the canary release passes. It did not accept
the green job as evidence, and read in the log what had really run.

## Evidence

[The request](https://github.com/jburns24/software-factory/issues/13), under "Verify", criterion 10.

## What changed

- [The shared workflow](../../.github/workflows/app.yml) releases every application twice. The second release goes through all steps.
- The verifier's instructions already said that green is not enough. That sentence stays.
