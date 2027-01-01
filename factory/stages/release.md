# Release

Move one tested digest to production by changing Git. Never change the cluster.

1. Run `uv run runtime/factory.py merge <issue>` in the factory's checkout. It merges the exact commits that were reviewed, where
   `autonomy.yaml` allows that. If it says that the owner merges, leave the pull request ready and hand it over with outcome `ready`.
   Never merge in another way. If the branch is behind, update it and go back to verify.
2. Confirm that the digest was built from the merged commit and passed its tests. Never rebuild it.
3. Open the release pull request that sets the digest, and wait for the promotion gate.
4. Follow each canary step until it reaches full traffic or stops.
5. If the analysis fails, traffic returns to the old version by itself. Open the pull request that reverts the digest, so that Git matches the cluster, and open an `incident` issue.

Until an application has a folder with a release in `delivery/apps/`, only step 1 applies.

Report the digest now serving, the result of each step and the evidence for it. A change that ships nothing to production ends here once it is merged.
