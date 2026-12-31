-- Run once per Supabase project, in the SQL editor. It creates a login that can read everything and write nothing,
-- and shows its new password once. The login has its own connection pool, so backups never use the app's connections.
-- To replace a lost password, run: drop role backup_reader;  and then run this file again.
create temp table new_login as
  select replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '') as password;

do $$
begin
  execute format(
    'create role backup_reader with login bypassrls connection limit 3 password %L',
    (select password from new_login)
  );
end
$$;

grant pg_read_all_data to backup_reader;
alter role backup_reader set default_transaction_read_only = on;

select password as backup_reader_password from new_login;
