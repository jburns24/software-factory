# A lost key stays hidden until the next restart

## What happened

We tested what happens when the cluster loses the key that opens its sealed secrets. We deleted the key and one unsealed
secret, and expected the secret to stay away. It came back at once.

The controller reads its keys when it starts and keeps them in memory. It went on repairing secrets with a key that no longer
existed in the cluster. The loss would have shown only at the next restart, perhaps months later and in the middle of something
else.

## Evidence

[The run](https://github.com/jburns24/software-factory/actions/runs/52911333946/job/163809256734) in which the test failed, and
[the test](../../tests/bootstrap/test_bootstrap.py) as it is now, with a restart before the secret is deleted.

## What changed

- A healthy cluster does not count as proof that the key is safe. The proof is `bootstrap.py check-key`, run on the saved copy.
- [The runbook](../runbooks/cluster.md) has the owner check that copy before the cluster gets the key.
- The test now restarts the controller first, sees the secret stay sealed, and only then restores the key.
