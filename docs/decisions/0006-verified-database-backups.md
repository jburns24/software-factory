# 0006: Back up databases nightly to locked storage, and restore every copy

- Status: Accepted
- Date: 2026-12-30

## Context

The apps are stateless ([0004](0004-stateless-cluster.md)), so everything that cannot be rebuilt is in Supabase. Its free
plan has no backups. The data is personal and this repository, with its workflow logs, is public. `monthly-budget`
already fills its pool of 15 connections. Everything has to be free.

## Decision

- A GitHub Actions job makes the backups at night. It needs neither the cluster nor a computer at home.
- Each copy is encrypted with `age` before it leaves the job, and stored in a private Backblaze B2 bucket. Object Lock
  stops anyone, including a holder of the storage key, from deleting it for 30 days.
- A backup counts only after it has been downloaded, restored into a throwaway Postgres and compared row count by row
  count with the source. This happens every night, not once a quarter.
- Backups use their own database login, `backup_reader`. It cannot write to the app's tables, and Supabase gives each
  login its own connection pool, so it takes no connections from the app.
- What to back up is declared per app in `delivery/apps/<app>/backup.toml`. A schema or file bucket that nobody declared
  fails the job instead of being missed quietly.
- The job uses only Python's standard library, because it holds the passwords.

## Rejected

- **A CronJob in the cluster:** the backup would share the fate of the cluster, and a missed run would go unseen.
- **Cloudflare R2:** same free size and already in use here, but it needs a payment method on file. B2 does not, so it
  cannot send a bill. Both speak S3, so moving means changing two settings.
- **A private Git repository or workflow artifacts:** Git never forgets personal data, and artifacts of a public
  repository are public.
- **`supabase db dump`:** it switches to the `postgres` login, which shares the app's pool and can write.
- **Paying for Supabase Pro:** it includes daily backups, but it is not free, and nobody would be testing the restore.

## Consequences

- At most about a day of data can be lost, and each night's log shows that the copy restores.
- The encryption key is the one thing that must not be lost. It lives in the owner's password manager.
- The drill compares row counts, not values. A dump that changed values but kept every row would pass.
- Personal data that was deleted in an app stays in the copies for up to a year.
- A run that never starts raises no alarm yet. The outside monitoring has to watch for it. (2026-12-31: it does,
  see [0008](0008-outside-in-monitoring.md).)
