"""Add a larger set of made-up demo data to the database named in .env.

Creates about 85 people, 200 encounters, one or two accounts per encounter and a
varied set of transactions per account (charges, payments, denials and payment
reversals). Dates are relative to today, so the data always looks recent.

Run from the project root, after the tables and rules are loaded:

    python database\\demo_data.py

Every run adds another full set. The random seed is fixed, so each run makes the
same names and amounts. Values are sent as query parameters, as in the app.
"""
import random
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ENCOUNTER_COUNT = 200
PATIENT_COUNT = 70

FIRST_NAMES = (
    'Avery', 'Blake', 'Camila', 'Dante', 'Elena', 'Felix', 'Grace', 'Hector', 'Isla', 'Jonah',
    'Keira', 'Liam', 'Maya', 'Nolan', 'Olivia', 'Priya', 'Quentin', 'Rosa', 'Samir', 'Tessa',
    'Uma', 'Victor', 'Willa', 'Xavier', 'Yara', 'Zane', 'Amara', 'Brooks', 'Celeste', 'Desmond',
    'Eliza', 'Gideon', 'Hazel', 'Imani', 'Jasper', 'Lena', 'Marcus', 'Nadia', 'Owen', 'Piper',
)
LAST_NAMES = (
    'Abbott', 'Bishop', 'Castillo', 'Delgado', 'Ellison', 'Fischer', 'Garrison', 'Hollis',
    'Ingram', 'Jensen', 'Kowalski', 'Lindqvist', 'Mercado', 'Novak', 'Okafor', 'Pruitt',
    'Quintero', 'Ramsey', 'Sato', 'Thornton', 'Underwood', 'Vasquez', 'Whitaker', 'Yamada',
    'Zimmerman', 'Barrow', 'Crane', 'Dorsey', 'Everly', 'Fontaine',
)

# Encounter type -> (length in hours, physician count, {type of service: procedures}).
# Each procedure has a typical price; charges vary around it.
ENCOUNTER_TYPES = {
    'Emergency': ((1, 9), 2, {
        'Wound Care': [('Wound Care', 143.23), ('Sutures', 210.00), ('Tetanus Shot', 65.40),
                       ('Rx Pain Relief', 22.09)],
        'Fracture Care': [('ER Visit Level 4', 650.00), ('X-Ray', 180.00),
                          ('Splint Application', 240.00), ('Rx Pain Relief', 22.09)],
        'Chest Pain Evaluation': [('ER Visit Level 5', 980.00), ('ECG', 120.50),
                                  ('Troponin Panel', 95.75), ('Chest X-Ray', 175.00)],
    }),
    'Outpatient': ((0.5, 2), 2, {
        'Annual Physical': [('Office Visit', 185.00), ('Lipid Panel', 48.30),
                            ('Comprehensive Metabolic Panel', 62.15)],
        'Vaccination': [('Office Visit', 120.00), ('Flu Vaccine', 42.50),
                        ('Vaccine Administration', 25.00)],
        'Follow-up Visit': [('Office Visit', 140.00), ('A1C Test', 39.95)],
    }),
    'Inpatient': ((24, 144), 2, {
        'Pneumonia Treatment': [('Room and Board', 2150.00), ('IV Antibiotics', 640.00),
                                ('Chest X-Ray', 175.00), ('Respiratory Therapy', 310.00)],
        'Appendectomy': [('Room and Board', 2150.00), ('Laparoscopic Appendectomy', 8900.00),
                         ('Anesthesia', 1450.00), ('Pathology', 260.00)],
        'Observation': [('Observation Stay', 1180.00), ('Blood Panel', 88.00)],
    }),
    'Oncology': ((1, 6), 2, {
        'MRI': [('MRI Diagnostics', 250.82), ('MRI Admin', 87.64), ('Contrast Agent', 135.00)],
        'Chemotherapy': [('Chemotherapy Infusion', 3200.00), ('Anti-nausea Rx', 74.20),
                         ('Blood Panel', 88.00)],
        'Radiation Therapy': [('Radiation Treatment', 2750.00), ('Treatment Planning', 980.00)],
    }),
    'Cardiology': ((1, 4), 1, {
        'Stress Test': [('Cardiac Stress Test', 720.00), ('ECG', 120.50)],
        'Echocardiogram': [('Echocardiogram', 1100.00), ('Office Visit', 185.00)],
    }),
    'Orthopedics': ((1, 5), 2, {
        'Knee Arthroscopy': [('Knee Arthroscopy', 5400.00), ('Anesthesia', 1450.00),
                             ('Knee Brace', 165.00)],
        'Physical Therapy': [('Therapeutic Exercise', 95.00), ('Manual Therapy', 88.00),
                             ('Ultrasound Therapy', 45.00)],
    }),
    'Radiology': ((0.5, 2), 1, {
        'CT Scan': [('CT Scan', 1350.00), ('Contrast Agent', 135.00)],
        'Ultrasound': [('Ultrasound', 420.00), ('Radiologist Reading', 110.00)],
    }),
}

PLANS = {
    'Aetna': ('Aetna Commercial Plus', 'Aetna Open Choice PPO'),
    'Blue Cross Blue Shield': ('BCBS PPO', 'BCBS HMO'),
    'Cigna': ('Cigna Open Access Plus', 'Cigna HMO'),
    'United Healthcare': ('UHC Choice Plus', 'UHC Medicaid'),
    'Humana': ('Humana Gold Plus',),
    'Medicaid': ('State Medicaid',),
}
MEDICARE = ('Medicare', 'Medicare Part B')
SELF_PAY = ('Self Pay', 'Self Pay')
DENIAL_CODES = ('Non-covered', 'Prior authorization required', 'Not medically necessary',
                'Duplicate claim', 'Timely filing', 'Patient not eligible',
                'Coordination of benefits')

rng = random.Random(5600)
today = date.today()


def money(value):
    return Decimal(f'{value:.2f}')


def random_name():
    return rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)


def random_dob(min_age, max_age):
    return today - timedelta(days=rng.randint(min_age * 365, max_age * 365))


def make_people():
    """Return (first, last, dob, role_type, specialty) for each new person."""
    people = []
    for encounter_type, (_, physician_count, _) in ENCOUNTER_TYPES.items():
        for _ in range(physician_count):
            people.append((*random_name(), random_dob(32, 66), 'Physician', encounter_type))
    for _ in range(PATIENT_COUNT):
        people.append((*random_name(), random_dob(1, 92), 'Patient', None))
    for _ in range(3):  # e.g. front desk staff
        people.append((*random_name(), random_dob(22, 60), 'Other', None))
    return people


def coverage_for(dob):
    """Pick a patient's primary insurance (carrier, plan)."""
    age = (today - dob).days // 365
    if age >= 65:
        return MEDICARE
    if rng.random() < 0.1:
        return SELF_PAY
    carrier = rng.choice(list(PLANS))
    return carrier, rng.choice(PLANS[carrier])


def bill_status(is_self_pay, days_since_visit):
    if days_since_visit < 3:
        return 'Unbilled'
    if days_since_visit < 30:
        return rng.choices(('Unbilled', 'Submitted', 'Paid'), (2, 5, 2))[0]
    if is_self_pay:
        return rng.choices(('Submitted', 'Paid'), (1, 3))[0]
    return rng.choices(('Submitted', 'Paid', 'Partial Denial', 'Denied'), (2, 11, 4, 2))[0]


def account_transactions(status, charges, service_day, posted):
    """Return (post_date, procedure, type, amount, denial_code) for an account."""
    rows = [(service_day, procedure, 'Charge', amount, None) for procedure, amount in charges]
    if status in ('Unbilled', 'Submitted'):
        return rows

    response_day = min(posted + timedelta(days=rng.randint(14, 45)), today)
    if status == 'Paid':
        denied = set()
    elif status == 'Denied':
        denied = set(range(len(charges)))
    else:  # Partial Denial: deny at least one charge, but not all
        denied = set(rng.sample(range(len(charges)), rng.randint(1, len(charges) - 1)))

    for index, (procedure, amount) in enumerate(charges):
        if index in denied:
            rows.append((response_day, procedure, 'Denial', money(0), rng.choice(DENIAL_CODES)))
            continue
        # Most charges are paid in full; some are paid at a contracted rate.
        paid = amount if rng.random() < 0.6 else money(amount * Decimal(rng.uniform(0.6, 0.95)))
        rows.append((response_day, procedure, 'Payment', -paid, None))
        # Now and then a payment is taken back and then posted again.
        if rng.random() < 0.08 and response_day + timedelta(days=10) <= today:
            reversal_day = response_day + timedelta(days=rng.randint(3, 10))
            rows.append((reversal_day, procedure, 'Reversal', paid, None))
            repost_day = min(reversal_day + timedelta(days=rng.randint(2, 20)), today)
            rows.append((repost_day, procedure, 'Payment', -paid, None))
    return rows


def make_charges(procedures, hours):
    """Price a random selection of the service's procedures."""
    chosen = [procedures[0]] + [p for p in procedures[1:] if rng.random() < 0.65]
    charges = []
    for procedure, price in chosen:
        amount = price * rng.uniform(0.9, 1.15)
        if procedure == 'Room and Board':
            amount *= max(1, round(hours / 24))  # charged per day
        charges.append((procedure, money(amount)))
    return charges


def patient_share():
    """Charges a patient owes directly, for a second Self Pay account."""
    return [(name, money(rng.choice(amounts))) for name, amounts in rng.sample([
        ('Copay', (25, 35, 50, 75)),
        ('Deductible', (150, 250, 500)),
        ('Coinsurance', (42.18, 87.50, 133.75, 210.40)),
    ], rng.randint(1, 2))]


def insert(conn, table, row):
    """Insert one row and return its new ID. Table and column names are fixed here."""
    columns = ', '.join(row)
    placeholders = ', '.join(['%s'] * len(row))
    key = 'transaction_id' if table == 'transactions' else f'{table}_id'
    query = f'insert into {table} ({columns}) values ({placeholders}) returning {key}'
    return conn.execute(query, list(row.values())).fetchone()[0]


def main():
    load_dotenv(Path(__file__).resolve().parent.parent / '.env')
    with psycopg.connect(connect_timeout=5) as conn:  # one transaction: all or nothing
        physicians = {encounter_type: [] for encounter_type in ENCOUNTER_TYPES}
        patients = []
        people = 0
        for first, last, dob, role, specialty in make_people():
            person_id = insert(conn, 'person', {
                'first_name': first, 'last_name': last, 'dob': dob, 'role_type': role})
            people += 1
            if role == 'Physician':
                physicians[specialty].append(person_id)
            elif role == 'Patient':
                patients.append((person_id, coverage_for(dob)))

        counts = {'encounter': 0, 'account': 0, 'transactions': 0}
        now = datetime.now().replace(second=0, microsecond=0)
        for _ in range(ENCOUNTER_COUNT):
            patient_id, coverage = rng.choice(patients)
            encounter_type = rng.choices(list(ENCOUNTER_TYPES), (5, 6, 2, 2, 2, 2, 2))[0]
            (min_hours, max_hours), _, services = ENCOUNTER_TYPES[encounter_type]
            service = rng.choice(list(services))
            hours = rng.uniform(min_hours, max_hours)
            # Spread over the last 18 months, on 5-minute boundaries.
            start = now - timedelta(minutes=5 * rng.randint(12 * 24 * 3, 12 * 24 * 545))
            end = min(start + timedelta(minutes=5 * round(hours * 12)), now)
            encounter_id = insert(conn, 'encounter', {
                'patient_id': patient_id, 'enc_st_dt_tm': start, 'enc_end_dt_tm': end,
                'encounter_type': encounter_type, 'type_of_service': service,
                'physician_id': rng.choice(physicians[encounter_type])})
            counts['encounter'] += 1

            accounts = [(coverage, make_charges(services[service], hours))]
            if coverage != SELF_PAY and rng.random() < 0.45:
                accounts.append((SELF_PAY, patient_share()))

            for (carrier, plan), charges in accounts:
                days_since_visit = (today - end.date()).days
                status = bill_status(carrier == 'Self Pay', days_since_visit)
                posted = None
                if status != 'Unbilled':
                    posted = min(end.date() + timedelta(days=rng.randint(1, 5)), today)
                    # Payers have not answered yet if the bill went out very recently.
                    if (today - posted).days < 14:
                        status = 'Submitted'
                # A partial denial needs one charge paid and another denied.
                if status == 'Partial Denial' and len(charges) < 2:
                    status = 'Denied'
                account_id = insert(conn, 'account', {
                    'encounter_id': encounter_id, 'carrier': carrier, 'health_plan': plan,
                    'bill_status': status, 'bill_posted_date': posted})
                counts['account'] += 1

                for post_date, procedure, kind, amount, code in account_transactions(
                        status, charges, end.date(), posted):
                    insert(conn, 'transactions', {
                        'account_id': account_id, 'post_date': post_date,
                        'procedure': procedure, 'transaction_type': kind,
                        'transaction_amount': amount, 'denial_code': code})
                    counts['transactions'] += 1

    print(f'Added {people} people, {counts["encounter"]} encounters, '
          f'{counts["account"]} accounts and '
          f'{counts["transactions"]} transactions.')


if __name__ == '__main__':
    main()
