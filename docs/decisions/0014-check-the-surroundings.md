# 0014: Let an application declare what it needs, and check that where it runs

- Status: Accepted
- Date: 2027-01-02

## Context

Tests replace everything outside the cluster with stand-ins. Problems with the real thing, such as a name that the cluster cannot find
or a tunnel that does not trust it, therefore appear only after a release.
[Two did](../learnings/2027-01-02-a-stand-in-hides-its-surroundings.md). Real addresses can be private, so neither this public
repository nor its CI may see them.

## Decision

- An application lists the variables that hold the addresses it calls. The list names variables, never values.
- The test cluster logs every DNS lookup. A lookup of something undeclared fails the application's checks, so the list stays complete.
- Argo CD runs a job before the new version, after the secrets. It tries each address from inside the cluster. If one fails, nothing is released.
- What can be seen without the cluster is checked on the pull request, and public pages are visited again after a promotion.

## Rejected

- **A check in the release analysis:** Argo Rollouts skips the analysis of a first release, which is when these problems appear.
- **An init container:** it would also run at every restart, and a device that is off would then take the application down.
- **Blocking undeclared connections with a network policy:** policies know addresses and not names, and a stand-in has another address.
- **A copy of the home network in the test cluster:** it would have to be kept equal by hand, and it would be public.
- **Making the outside checks required:** an outage elsewhere would block every merge.

## Consequences

- A release waits while something it needs is down. `mayBeOff` exempts a device that is often off, but its name must still be found.
- An address without a name makes no lookup, so a fixed IP address that nobody declared goes unnoticed.
- The job proves that something answers, not that it is the right thing or accepts the password.
- The first real run of these checks is the first application that the cluster pulls.
