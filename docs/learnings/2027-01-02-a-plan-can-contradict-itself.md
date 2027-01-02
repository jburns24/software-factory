# A plan can contradict itself, and only the build shows it

## What happened

The factory built its first application outside this repository: an API for a small computer next to a machine, and a web page
that controls it. Both were built and tested against stand-ins, and nobody wrote code but the agents.

The plan of the API said when to conclude that the machine has lost power: when its temperature has not risen for 60 seconds. A few
lines further down, it allowed 45 seconds for noticing. The builder saw that both cannot hold, kept the rule and said so. The
verifier measured up to 141 seconds and sent it back. That cost the only repeated round of the two builds.

Three more things came up:

- **The agents could not see how things are hosted.** They may read only the repositories they change, and the request said "like
  the others".
- **Good advice had nowhere to go.** The reviews found eight points worth fixing, none of them a reason to stop. They would have been
  forgotten with the closed request.
- **The page works and looks plain.** No instruction says anything about design, so no agent thought about it.

## Evidence

Both applications live in private repositories, so their requests cannot be linked. The API took two rounds and the page one. From the
first instruction to two reviewed pull requests took two hours and twenty minutes.

## What changed

- The planner checks the numbers in its criteria against its own design. The builder meets the criterion when the two disagree.
- Triage can name repositories that the agents read but never change.
- The handoff puts advice that nobody acted on in an issue.
- Still open: a standard for how pages look.
