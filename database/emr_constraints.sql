--This file outlines the constraints that were created for the Mock EMR system

--Person
--Role type is required and must be an allowed value
alter table person alter column role_type set not null;
alter table person add constraint person_role_type_allowed
    check (role_type in ('Physician', 'Patient', 'Other'));

--A date of birth cannot be in the future
alter table person add constraint person_dob_not_future
    check (dob <= current_date);


--Encounter
--An encounter cannot end before it starts
alter table encounter add constraint encounter_end_after_start
    check (enc_end_dt_tm >= enc_st_dt_tm);


--Account
--Bill status is required and must be an allowed value
alter table account alter column bill_status set not null;
alter table account add constraint account_bill_status_allowed
    check (bill_status in ('Unbilled', 'Submitted', 'Denied', 'Partial Denial', 'Paid'));

--An account has a bill posted date only once it has been billed
alter table account add constraint account_posted_date_matches_status
    check ((bill_status = 'Unbilled') = (bill_posted_date is null));


--Transactions
--Transaction type is required and must be an allowed value
alter table transactions alter column transaction_type set not null;
alter table transactions add constraint transactions_type_allowed
    check (transaction_type in ('Charge', 'Payment', 'Denial', 'Reversal'));

--Transaction amount is required and can have at most two decimal places
alter table transactions alter column transaction_amount set not null;
alter table transactions add constraint transactions_amount_two_decimals
    check (scale(transaction_amount) <= 2 and transaction_amount not in ('NaN', 'Infinity', '-Infinity'));

--Only denials, and every denial, have a denial code
alter table transactions add constraint transactions_denial_code
    check ((transaction_type = 'Denial') = (denial_code is not null));


--Encounter trigger
--An encounter's patient and physician must hold that role
--A trigger is needed because a check constraint cannot look at another table
create or replace function check_encounter_roles() returns trigger
language plpgsql as $$
begin
    if tg_op = 'INSERT' or new.patient_id is distinct from old.patient_id then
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
