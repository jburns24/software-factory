# Implement

Make the smallest change that meets the acceptance criteria.

1. Read the repository's `AGENTS.md` and `README.md` first, and follow them.
2. Write a failing test for the first criterion and see it fail for the reason you expect.
3. Make it pass. Repeat for each criterion.
4. Run the repository's own checks locally before you push. Start the program and use it once as a visitor would. If it has a page,
   start from the page standard, take screenshots of every state on a phone and on a wide screen, and look at them. Improve what
   looks plain or confusing before you hand over.
5. Open a pull request that fills in the repository's template, or else says what changed, its class, the evidence, and how to roll
   back. Use one pull request per repository. Mark it ready for review.
6. Report as soon as you have pushed. The foreman waits for CI, and comes back to you with a red check or an open review
   conversation. Both are yours: fix what is wrong, answer and resolve the conversation.

A criterion that protects against a hazard is tested by causing the failure, such as killing the program, and by watching the
other side. Code that would handle it is not enough.

If the specification contradicts itself, meet the acceptance criterion and name the deviation in the pull request. Never hand over a
criterion that you know fails.

Never skip, delete or loosen a test or a check to get to green. If a check is wrong, say so and change it in its own pull request.
Never commit a secret, a home network address or a device name. Assume that every repository becomes public one day.

If pull requests are listed below, this is another round, also when the plan changed in between. Push to the same pull request, meet
the current criteria, and fix every blocking finding of the last verdict. Answer each one with the commit that addresses it. A
hazard that the owner has accepted since then is settled: leave it, and say so instead.
