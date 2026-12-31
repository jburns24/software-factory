---
title: Build your own
description: The order we would follow again, starting from nothing.
---

This is the order we would follow again. It will grow as the factory does.

## What we have done

1. **Decide where data lives.** It limits every later choice. If a node can take your data with it, start there. We
   [found out the hard way](/software-factory/learnings/2026-12-29-storage-was-one-machine/).
2. **Choose public or private with care.** Public repositories on GitHub's free plan get unlimited build minutes and
   enforceable rules. In return, everything you push is published, history included.
   [Scan for secrets](https://github.com/jburns24/software-factory/blob/main/.gitleaks.toml) from the first commit.
3. **Write the factory down before you run it.** Name the roles, stages and points where a person decides. Ours is about
   [a hundred lines](https://github.com/jburns24/software-factory/blob/main/factory/factory.yaml) and a short brief for each agent.
4. **Check the definition, then break it.** Make sure a mistake
   [turns the build red](/software-factory/learnings/2026-12-30-check-that-the-check-fails/) with a message that says what to fix.
5. **Protect the main branch.** Decide what a machine enforces and what is only advice, and
   [write down the difference](/software-factory/decisions/0005-deterministic-gates/). Then make sure that the rules
   [have been applied](/software-factory/learnings/2026-12-30-settings-as-code-need-a-hand/).
6. **Publish what you learn.** Generate it from the records you already keep, so that it costs nothing extra.

## What comes next

These steps are _planned_, so treat them as intentions and not as advice from experience.

7. **Watch from outside** before you automate releases, so that you can tell whether they work.
8. **Build one good path to production** and try it with a sample application, including a rollback.
9. **Let the cluster pull its releases**, and test that it undoes a manual change.
10. **Move one real application** end to end.
11. **Start the agents** on a path that is already safe without them.
12. **Tune the agents** against test cases taken from real work.
