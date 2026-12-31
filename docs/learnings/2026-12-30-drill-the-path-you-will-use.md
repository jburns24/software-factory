# A restore drill proves only the path it takes

## What happened

Every backup is restored into a throwaway database before it counts. That drill passed, and so did a test of the tool
that a person would use after a real loss. An automated reviewer still found three ways for that tool to fail or to
lose data:

- It loaded the app's tables before the sign-in accounts, so a table that refers to an account would have stopped it.
- It left out enrolled second factors, and its row count did not look at them, so it would have reported success.
- It changed the database first, and only then found that the folder for the stored files was already in use.

The drill could not see any of this. It restores a whole copy into plain Postgres, while a real recovery loads selected
parts into a new Supabase project. The two share the backup, but not the steps. The test did take the real path, but its
sample data had no second factor and no table that refers to an account.

## Evidence

[Pull request 2](https://github.com/jburns24/software-factory/pull/2) has the three findings and the answer to each.

## What changed

- [The recovery test](../../platform/backups/test_backup_restore.py) now has a table that refers to an account, an
  enrolled second factor and a folder in use. It runs on every pull request that touches the backups.
- The restore compares every sign-in table that had rows, instead of two that were named by hand.

Ask of any drill: which steps of the real recovery does it skip?
