"""Checks what the user entered and converts it for saving."""
import re
from datetime import date, datetime
from decimal import Decimal

# Month first, as shown on the forms. Year first is also accepted.
DATE_FORMATS = ('%m/%d/%Y', '%Y-%m-%d')
# 24-hour, or 12-hour with AM/PM.
TIME_FORMATS = ('%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M:%S %p', '%I:%M%p')
DATETIME_FORMATS = tuple(f'{d} {t}' for d in DATE_FORMATS for t in TIME_FORMATS)
# Digits with at most two after the decimal point.
AMOUNT = re.compile(r'[+-]?(\d+(\.\d{0,2})?|\.\d{1,2})')

# Rules that look at a whole record, by table, as (test, message) pairs. Each test
# gets the converted values and returns True if the record is valid. These match
# the check constraints in database/emr_constraints.sql.
RECORD_RULES = {
    'person': [
        (lambda v: v['dob'] is None or v['dob'] <= date.today(),
         'Date of Birth cannot be in the future.'),
    ],
    'encounter': [
        (lambda v: v['enc_st_dt_tm'] is None or v['enc_end_dt_tm'] is None
                   or v['enc_end_dt_tm'] >= v['enc_st_dt_tm'],
         'Encounter End Date/Time cannot be before the Encounter Start Date/Time.'),
    ],
    'account': [
        (lambda v: v['bill_status'] != 'Unbilled' or v['bill_posted_date'] is None,
         'An Unbilled account cannot have a Bill Posted Date. Clear the date or change the status.'),
        (lambda v: v['bill_status'] == 'Unbilled' or v['bill_posted_date'] is not None,
         'Bill Posted Date is required unless the Bill Status is Unbilled.'),
    ],
    'transactions': [
        (lambda v: v['transaction_type'] != 'Denial' or v['denial_code'] is not None,
         'A Denial must have a Denial Code.'),
        (lambda v: v['transaction_type'] == 'Denial' or v['denial_code'] is None,
         'Only a Denial can have a Denial Code. Clear the code or change the type.'),
    ],
}


def _parse_time(text, formats):
    """Return text read with the first matching format, or None."""
    text = ' '.join(text.split())
    for time_format in formats:
        try:
            return datetime.strptime(text, time_format)
        except ValueError:
            pass
    return None


def check_values(table, values, people):
    """Check the submitted values for a table.

    people holds the options of each name drop-down. Returns (values to save, None),
    or (None, message) describing the first problem found.
    """
    checked = dict(values)
    for column in table.columns:
        value = values[column.name]
        if column.required and value is None:
            return None, f'{column.label} is required.'
        if column.choices and value not in column.choices:
            return None, f'{column.label} must be one of: {", ".join(column.choices)}.'
        if column.role and (value is not None or column.required):
            if value not in {str(person_id) for person_id, _ in people[column.name]}:
                return None, f'{column.relation} must be a person whose role is {column.role}.'
        if value is None:
            continue

        if column.input_type == 'date':
            parsed = _parse_time(value, DATE_FORMATS)
            if parsed is None:
                return None, (f'{column.label} must be a real date typed as MM/DD/YYYY, '
                              'such as 10/31/1987.')
            checked[column.name] = parsed.date()
        elif column.input_type == 'datetime':
            parsed = _parse_time(value, DATETIME_FORMATS)
            if parsed is None:
                return None, (f'{column.label} must be a real date and time typed as '
                              'MM/DD/YYYY HH:MM, such as 10/31/2026 14:30 or 10/31/2026 2:30 PM.')
            checked[column.name] = parsed
        elif column.input_type == 'decimal':
            if not AMOUNT.fullmatch(value):
                return None, (f'{column.label} must be a number with no more than '
                              'two decimal places.')
            # Always save two places, so 5 is stored as 5.00.
            checked[column.name] = Decimal(f'{Decimal(value):.2f}')

    for test, message in RECORD_RULES.get(table.name, ()):
        if not test(checked):
            return None, message
    return checked, None
