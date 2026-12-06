--This file contains preliminary data inserts used to create the frontend application
--A python script was later used to generate additional rows

insert into person (first_name, last_name, dob, role_type) values
    ('Beaty', 'Cannon', '2001-08-09'::date, 'Patient'),
    ('Kaylee', 'Zuber', '1987-10-31'::date, 'Patient'),
    ('Holden', 'Carpenter', '1978-02-04'::date, 'Physician'),
    ('Quinn', 'Allen', '1986-12-18'::date, 'Physician');

insert into encounter (patient_id, enc_st_dt_tm, enc_end_dt_tm, encounter_type, type_of_service, physician_id) values
    (1, current_timestamp - interval '2 hours', current_timestamp,
        'Emergency', 'Wound Care', 3),
    (2, current_timestamp - interval '1 day', current_timestamp - interval '3 hours',
        'Oncology', 'MRI', 4);

insert into account (encounter_id, carrier, health_plan, bill_status, bill_posted_date) values
    (1, 'Aetna', 'Aetna Commercial Plus', 'Submitted', current_date),
    (1, 'Self Pay', 'Self Pay', 'Unbilled', null),
    (2, 'United Healthcare', 'UHC Medicaid', 'Partial Denial', current_date - 1);

insert into transactions (account_id, post_date, procedure, transaction_type, transaction_amount, denial_code) values
    (1, current_date, 'Wound Care', 'Charge', 143.23, null),
    (1, current_date, 'Rx Pain Relief', 'Charge', 22.09, null),
    (2, current_date, 'Copay', 'Charge', 50.00, null),
    (3, current_date - 1, 'MRI Diagnostics', 'Charge', 250.82, null),
    (3, current_date - 1, 'MRI Admin', 'Charge', 87.64, null),
    (3, current_date - 1, 'MRI Diagnostics', 'Payment', -250.82, null),
    (3, current_date - 1, 'MRI Admin', 'Denial', 0, 'Non-covered');
