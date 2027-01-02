# A stand-in hides the surroundings of the thing it replaces

## What happened

A web page for a device at home went live by hand. It had passed its tests, and then failed twice:

- **Its pods could not find the device.** The name exists only in the home network's DNS, and the cluster asks a public one. The nodes
  do know the name, so trying it on a node suggested that all was well.
- **Every page answered 502.** Cloudflare's tunnel checks the certificate of the ingress controller, and nobody had told it which name
  to expect.

Neither was a fault in the program, and the factory would have missed both. It tests a device with a stand-in in the same cluster. The
stand-in answers like the device, but it is found, reached and trusted in a different way.

## Evidence

The release was made outside this repository, so there is no public record of it. The tests for both problems are
[here](../../tests/golden_path/test_needs.py) and [here](../../platform/surroundings/test_surroundings.py).

## What changed

- An application declares what it needs, and the test cluster reports what it used without declaring it.
- The cluster tries every need before a new version starts, with the addresses and the DNS that the version gets.
- Public addresses, images and secrets are checked on the pull request, and pages again after a promotion.
  [The runbook](../runbooks/live-only-problems.md) says what is caught where.
- Ask from where the program will ask. A check on the node, or on a laptop, answers a different question.
