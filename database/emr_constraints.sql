-- Rules enforced by the database, matching the checks made by the application.
-- Run after emr_tables.sql. Safe on a new or existing database, and safe to rerun.
-- All or nothing: if any existing row breaks a rule, nothing is changed.

begin;

-- Replace a status from the first version of the sample data.
update account set bill_status = 'Unbilled' where bill_status = 'Did not final bill';

alter table person
    alter column role_type set not null,
    drop constraint if exists person_role_type_allowed,
    add constraint person_role_type_allowed
        check (role_type in ('Physician', 'Patient', 'Other'));

alter table account
    alter column bill_status set not null,
    drop constraint if exists account_bill_status_allowed,
    add constraint account_bill_status_allowed
        check (bill_status in ('Unbilled', 'Submitted', 'Denied', 'Partial Denial', 'Paid'));

alter table transactions
    alter column transaction_type set not null,
    drop constraint if exists transactions_type_allowed,
    add constraint transactions_type_allowed
        check (transaction_type in ('Charge', 'Payment', 'Denial', 'Reversal')),
    -- A check rejects extra decimal places; numeric(12,2) would silently round them.
    -- NaN and the infinities have no scale, so they are excluded by name.
    drop constraint if exists transactions_amount_two_decimals,
    add constraint transactions_amount_two_decimals
        check (scale(transaction_amount) <= 2
               and transaction_amount not in ('NaN', 'Infinity', '-Infinity'));

-- An encounter's patient and physician must hold that role. This needs a trigger
-- because a check constraint cannot look at another table. Only new or changed
-- links are checked, so an encounter keeps its people if their role changes later.
create or replace function check_encounter_roles() returns trigger
language plpgsql as $$
begin
    if tg_op = 'INSERT' or new.patient_id is distinct from old.patient_id then
        -- "for share" stops the role changing before this transaction finishes.
        perform 1 from person
            where person_id = new.patient_id and role_type = 'Patient' for share;
        if not found then
            raise exception 'Patient must be a person whose role is Patient.'
                using errcode = 'check_violation';
        end if;
    end if;

    if new.physician_id is not null
            and (tg_op = 'INSERT' or new.physician_id is distinct from old.physician_id) then
        perform 1 from person
            where person_id = new.physician_id and role_type = 'Physician' for share;
        if not found then
            raise exception 'Physician must be a person whose role is Physician.'
                using errcode = 'check_violation';
        end if;
    end if;

    return new;
end;
$$;

create or replace trigger encounter_roles
    before insert or update on encounter
    for each row execute function check_encounter_roles();

commit;
