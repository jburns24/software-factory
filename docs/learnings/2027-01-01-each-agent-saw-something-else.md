# Each agent found what the one before could not see

## What happened

The factory's first own build was a small page that says when to start each dish. Its agents shared nothing but the request and the
written results, and each one found a real fault that everything before it had passed:

- **The planner** saw that the build and the factory's own pull request were about to use the same branch.
- **The verifier** used the page on a small screen, and found times broken in the middle of a number. The tests measured font sizes,
  and those were right. It also saw that a green cluster test had never tested a gradual release.
- **The reviewer** wrote "2 hrs 15 mins" and got a plan for 15 minutes. All eleven criteria had passed, because the specification
  did not think of that spelling either.

## Evidence

[The request](https://github.com/jburns24/software-factory/issues/13) has every step, and [the pull request](https://github.com/jburns24/software-factory/pull/14) has the fixes.

## What changed

- Each agent now works in a folder of its own. The second verifier had reused the scripts of the first.
- An agent no longer waits for something only the foreman can do. That cost the first run an hour.
- Still open: every round repeats all cluster tests of the repository, also for a change that cannot affect them.
