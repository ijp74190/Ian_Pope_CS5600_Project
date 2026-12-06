--This file contains the initial create statements and table references
--Additional constraints and indexes are defined in other files

create table person (
    person_id bigserial primary key,
    first_name text,
    last_name text,
    dob date,
    role_type text
);

create table encounter (
    encounter_id bigserial primary key,
    patient_id bigint not null references person,
    enc_st_dt_tm timestamp,
    enc_end_dt_tm timestamp,
    encounter_type text,
    type_of_service text,
    physician_id bigint references person
);

create table account (
    account_id bigserial primary key,
    encounter_id bigint not null references encounter,
    carrier text,
    health_plan text,
    bill_status text,
    bill_posted_date date
);

create table transactions (
    transaction_id bigserial primary key,
    account_id bigint not null references account,
    post_date date not null,
    procedure text,
    transaction_type text,
    transaction_amount numeric,
    denial_code text
);
