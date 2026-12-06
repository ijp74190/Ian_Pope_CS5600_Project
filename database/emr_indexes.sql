-- Indexes on the foreign key columns. Postgres indexes primary keys automatically,
-- but not the columns that point to them. These keep a record's detail page fast
-- (it looks up the rows that point to it) as the tables grow.
-- Run after emr_tables.sql. Safe on a new or existing database, and safe to rerun.

create index if not exists encounter_patient_id_idx on encounter (patient_id);
create index if not exists encounter_physician_id_idx on encounter (physician_id);
create index if not exists account_encounter_id_idx on account (encounter_id);
create index if not exists transactions_account_id_idx on transactions (account_id);
