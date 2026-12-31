# Back up and restore a database

`recipes` and `monthly-budget` keep their data in Supabase, whose free plan has no backups. Every night
[`database-backup.yml`](../../.github/workflows/database-backup.yml) copies each app's data to a private bucket at
Backblaze, then downloads the copy, restores it into a throwaway database and compares every row count. A copy that
fails this drill is never marked verified.

| | |
| --- | --- |
| Most data you can lose | About a day |
| Kept | Nightly copies for 35 days, one a month for a year ([`policy.toml`](../../platform/backups/policy.toml)) |
| Included | The app's tables, sign-in accounts with their second factors, and stored files such as recipe photos |
| Left out | Live sessions, sign-in logs, Vault secrets, settings made in the Supabase dashboard, and triggers or rules an app added to Supabase's own `auth` and `storage` tables |
| Who can read a copy | Only the holder of the `BACKUP_AGE_IDENTITY` key |

**Keep `BACKUP_AGE_IDENTITY` in your password manager.** GitHub cannot show it again, and without it no backup opens.

## Set up

Values go straight into GitHub. Never paste them into a chat, an issue or a file.

1. **Supabase, once per project.** In the SQL editor, run
   [`create_reader.sql`](../../platform/backups/create_reader.sql). It shows a new password once. Then open **Connect**
   and copy the **Session pooler** string (port 5432). In it, change the user from `postgres.` to `backup_reader.`,
   keeping what follows the dot, and use the new password.
2. **Backblaze.** Create an account at <https://www.backblaze.com/sign-up/cloud-storage>. It needs no card. Create a
   bucket with files **Private** and **Object Lock** enabled. Then, under **Application Keys**, add a key limited to that
   bucket with **Read and Write** access.
3. **Encryption key.** Run `age-keygen` on your own machine. Save the line that starts with `AGE-SECRET-KEY-` in your
   password manager.
4. **GitHub.** In the repository's settings, under **Environments**, create `backups`. Under **Deployment branches and
   tags**, allow only `main`. Then add:

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `RECIPES_DB_URL` | The edited string for recipes |
| Secret | `MONTHLY_BUDGET_DB_URL` | The edited string for monthly-budget |
| Secret | `BACKUP_AGE_IDENTITY` | The `AGE-SECRET-KEY-` line |
| Secret | `BACKUP_S3_KEY_ID` | Backblaze `keyID` |
| Secret | `BACKUP_S3_KEY` | Backblaze `applicationKey` |
| Variable | `BACKUP_S3_ENDPOINT` | The endpoint shown on the bucket |
| Variable | `BACKUP_S3_BUCKET` | The bucket's name |

Finish by running **database backup** from the Actions tab. Two green `backup` jobs mean both apps have a backup that
restores.

## Restore

Restore into a new Supabase project, never over the old one. The tool refuses a database that has tables or users.

1. Create the new project and copy its **Session pooler** string, this time with the `postgres.` user.
2. On your own machine, with `docker`, `age` and `aws` installed, set `BACKUP_AGE_IDENTITY`, the four `BACKUP_S3_`
   values, and `TARGET_DB_URL` to the new project's string.
3. See what there is, then restore the newest verified copy, or name one with `--key`:

   ```sh
   platform/backups/backup.py list recipes
   platform/backups/backup.py restore recipes
   ```

4. For recipes, create a public bucket named `recipe-images` in the new project, and upload the contents of
   `restored-files/recipe-images/` to it with the same folders.
5. Set up Google sign-in again in the new project, then give the app the new project's address and keys. The recipes
   web image has the address built in, so it has to be built again.
6. Run `create_reader.sql` in the new project and update the app's `_DB_URL` secret, so that backups follow the move.

If only some rows were lost, restore into a new project in the same way and copy those rows back.

## When the nightly backup fails

The workflow opens an issue labelled `incident`. The log names the step that failed.

| The log says | Do this |
| --- | --- |
| `password authentication failed` or `Tenant or user not found` | Check the `_DB_URL` secret. If the project is paused, resume it in Supabase |
| `have tables but are not in backup.toml`, or `buckets hold files` | Add the new schema or bucket to `delivery/apps/<app>/backup.toml` |
| `the restore drill failed` | Read the private log with `platform/backups/backup.py failure <app>` on your own machine |
| `server version mismatch` | Supabase moved to a newer Postgres. Raise `postgres_image` in `policy.toml` |
| `not locked` | The bucket was created without Object Lock |

GitHub stops scheduled workflows after 60 days without a commit in a public repository, and then nothing fails, because
nothing runs. Until the outside monitoring watches for a missing backup, check the Actions tab after a quiet spell.

## Add an app

Create `delivery/apps/<app>/backup.toml`, and pass its `<APP>_DB_URL` secret in the workflow, next to the others. A
test fails if you forget the second part.
