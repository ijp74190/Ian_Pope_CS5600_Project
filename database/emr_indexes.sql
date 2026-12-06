--This file outlines indexes that were created for the Mock EMR system
--Postgres automatically indexes on the primary key and are not included in this file

--Create indexes on the foreign keys in the tables
create index if not exists encounter_patient_id_idx on encounter (patient_id);
create index if not exists encounter_physician_id_idx on encounter (physician_id);
create index if not exists account_encounter_id_idx on account (encounter_id);
create index if not exists transactions_account_id_idx on transactions (account_id);
