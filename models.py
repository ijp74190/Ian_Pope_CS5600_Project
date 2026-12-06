"""Table definitions and the queries that run against them.

Every user-supplied *value* is sent to Postgres as a query parameter (%s), so it
is never interpreted as SQL. Table and column *names* cannot be parameters, so
they are taken only from the definitions below and quoted with sql.Identifier.
The definitions mirror database/emr_tables.sql, and their drop-down values and
roles mirror database/emr_constraints.sql.
"""
from dataclasses import dataclass
from math import ceil

from psycopg import sql

from db import get_db


@dataclass(frozen=True)
class Column:
    name: str
    label: str
    input_type: str = 'text'  # 'text', 'number', 'date', 'datetime' or 'decimal'
    required: bool = False
    references: str | None = None  # table a foreign key points to
    choices: tuple[str, ...] = ()  # if set, the only values allowed (a drop-down)
    role: str | None = None  # if set, a drop-down of people with this role_type
    hint: str | None = None  # short help shown under the field on forms

    @property
    def relation(self):
        """What a foreign key points to, e.g. 'Physician' for 'Physician ID'."""
        return self.label.removesuffix(' ID')

    @property
    def display_label(self):
        """Heading for the column. Person drop-downs show a name, not an ID."""
        return self.relation if self.role else self.label


@dataclass(frozen=True)
class Table:
    name: str
    label: str
    primary_key: str
    columns: tuple[Column, ...]  # every column except the primary key

    @property
    def all_columns(self):
        """Every column, starting with the primary key."""
        return (Column(self.primary_key, f'{self.label} ID'),) + self.columns

    @property
    def column_names(self):
        return [column.name for column in self.all_columns]


TABLES = {table.name: table for table in (
    Table('person', 'Person', 'person_id', (
        Column('first_name', 'First Name'),
        Column('last_name', 'Last Name'),
        Column('dob', 'Date of Birth', 'date', hint='Cannot be in the future.'),
        Column('role_type', 'Role Type', required=True,
               choices=('Physician', 'Patient', 'Other')),
    )),
    Table('encounter', 'Encounter', 'encounter_id', (
        Column('patient_id', 'Patient ID', 'number', required=True, references='person',
               role='Patient'),
        Column('enc_st_dt_tm', 'Encounter Start Date/Time', 'datetime'),
        Column('enc_end_dt_tm', 'Encounter End Date/Time', 'datetime',
               hint='Cannot be before the start. Leave blank if the encounter is ongoing.'),
        Column('encounter_type', 'Encounter Type'),
        Column('type_of_service', 'Type of Service'),
        Column('physician_id', 'Physician ID', 'number', references='person',
               role='Physician'),
    )),
    Table('account', 'Account', 'account_id', (
        Column('encounter_id', 'Encounter ID', 'number', required=True, references='encounter'),
        Column('carrier', 'Carrier'),
        Column('health_plan', 'Health Plan'),
        Column('bill_status', 'Bill Status', required=True,
               choices=('Unbilled', 'Submitted', 'Denied', 'Partial Denial', 'Paid')),
        Column('bill_posted_date', 'Bill Posted Date', 'date',
               hint='Required once billed. Leave blank while the status is Unbilled.'),
    )),
    Table('transactions', 'Transaction', 'transaction_id', (
        Column('account_id', 'Account ID', 'number', required=True, references='account'),
        Column('post_date', 'Post Date', 'date', required=True),
        Column('procedure', 'Procedure'),
        Column('transaction_type', 'Transaction Type', required=True,
               choices=('Charge', 'Payment', 'Denial', 'Reversal')),
        Column('transaction_amount', 'Transaction Amount', 'decimal', required=True,
               hint='Payments are negative. Denials are 0.00.'),
        Column('denial_code', 'Denial Code',
               hint='Required for a Denial. Leave blank for other types.'),
    )),
)}


# Rows shown per page. Lists fetch only one page at a time from the database.
PAGE_SIZE = 25


@dataclass(frozen=True)
class Page:
    """One page of rows from a longer result."""
    records: list
    number: int  # 1 for the first page
    total: int  # rows on all pages together
    size: int = PAGE_SIZE

    @property
    def pages(self):
        return max(1, ceil(self.total / self.size))

    @property
    def first(self):
        """Position of the first row on this page, counting from 1."""
        return (self.number - 1) * self.size + 1 if self.records else 0

    @property
    def last(self):
        return self.first + len(self.records) - 1 if self.records else 0


# A person's name as 'Last, First'. Only for use in a query on the person table.
_PERSON_NAME = sql.SQL(
    "coalesce(nullif(concat_ws(', ', nullif(last_name, ''), nullif(first_name, '')), ''),"
    " 'Unnamed')")


def _select(table):
    """Select every column, plus '<column>_name' for each column holding a person."""
    columns = [sql.Identifier(name) for name in table.column_names]
    columns += [
        sql.SQL('(select {name} from person where person.person_id = {link}) as {alias}').format(
            name=_PERSON_NAME,
            link=sql.Identifier(table.name, column.name),
            alias=sql.Identifier(f'{column.name}_name'),
        )
        for column in table.columns if column.role
    ]
    return sql.SQL('select {columns} from {table}').format(
        columns=sql.SQL(', ').join(columns),
        table=sql.Identifier(table.name),
    )


def _escape_like(term):
    """Make %, _ and backslash in a search term match literally."""
    return term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def _fetch_page(table, where, params, number):
    """Return one Page of the table's rows that match a where clause.

    Counts the matches first, so that a page number past the end shows the last page.
    """
    count = sql.SQL('select count(*) as total from {}').format(sql.Identifier(table.name))
    total = get_db().execute(count + where, params).fetchone()['total']
    number = min(max(number, 1), max(1, ceil(total / PAGE_SIZE)))
    query = _select(table) + where + sql.SQL(' order by {} limit %s offset %s').format(
        sql.Identifier(table.primary_key))
    records = get_db().execute(query, params + [PAGE_SIZE, (number - 1) * PAGE_SIZE]).fetchall()
    return Page(records, number, total)


def search(table, term='', column=None, page=1):
    """Return a Page of all rows, or of those containing term (case-insensitive).

    Searches one column if a valid column name is given, otherwise all columns.
    Person columns are searched by name, as 'Last, First' or 'First Last'.
    """
    where = sql.SQL('')
    params = []
    if term:
        targets = [c for c in table.all_columns if c.name == column] or table.all_columns
        pattern = f'%{_escape_like(term)}%'
        conditions = []
        for target in targets:
            if target.role:
                conditions.append(sql.SQL(
                    'exists (select 1 from person where person.person_id = {link}'
                    " and ({name} ilike %s or concat_ws(' ', first_name, last_name) ilike %s))"
                ).format(link=sql.Identifier(table.name, target.name), name=_PERSON_NAME))
                params += [pattern, pattern]
            else:
                conditions.append(
                    sql.SQL('{}::text ilike %s').format(sql.Identifier(target.name)))
                params.append(pattern)
        where = sql.SQL(' where ') + sql.SQL(' or ').join(conditions)
    return _fetch_page(table, where, params, page)


def get(table, record_id):
    """Return one row by primary key, or None."""
    query = _select(table) + sql.SQL(' where {} = %s').format(
        sql.Identifier(table.primary_key))
    return get_db().execute(query, [record_id]).fetchone()


def parents(table, record):
    """Return every record above this one, nearest level first.

    Each item is (relation, table, record). Foreign keys are followed all the way
    up, so an account yields its encounter, then that encounter's people.
    """
    found = []
    pending = [(table, record)]
    for child_table, child in pending:  # pending grows as parents are found
        for column in child_table.columns:
            if column.references and child[column.name] is not None:
                parent_table = TABLES[column.references]
                parent = get(parent_table, child[column.name])
                if parent is not None:
                    found.append((column.relation, parent_table, parent))
                    pending.append((parent_table, parent))
    return found


def children(table, record_id, pages=None):
    """Return the records one level below this one, a page at a time.

    Each item is (title, table, foreign key column, Page), one per foreign key
    pointing here. pages maps a foreign key column's name to the page number to
    show for it; the first page is shown otherwise.
    """
    pages = pages or {}
    groups = []
    for child_table in TABLES.values():
        for column in child_table.columns:
            if column.references != table.name:
                continue
            title = f'{child_table.label}s'
            if column.relation != table.label:
                title += f' as {column.relation}'  # e.g. 'Encounters as Physician'
            where = sql.SQL(' where {} = %s').format(sql.Identifier(column.name))
            page = _fetch_page(child_table, where, [record_id], pages.get(column.name, 1))
            groups.append((title, child_table, column, page))
    return groups


def account_balance(account_id):
    """Return the sum of all of an account's transaction amounts (0 if it has none)."""
    query = ('select coalesce(sum(transaction_amount), 0) as balance'
             ' from transactions where account_id = %s')
    return get_db().execute(query, [account_id]).fetchone()['balance']


def people_options(role, keep_id=None):
    """Return (person_id, description) for everyone with a role, in name order.

    keep_id also includes the person already saved on a record, even if their role
    has since changed, so that editing the record cannot silently drop them.
    """
    query = _select(TABLES['person']) + sql.SQL(
        ' where role_type = %s or person_id = %s'
        ' order by last_name, first_name, person_id')
    options = []
    for person in get_db().execute(query, [role, keep_id]).fetchall():
        name = ', '.join(filter(None, (person['last_name'], person['first_name'])))
        # Date of birth and ID tell apart people who share a name.
        details = f'ID {person["person_id"]}'
        if person['dob']:
            details = f'DOB {person["dob"]}, {details}'
        text = f'{name or "Unnamed"} ({details})'
        if person['role_type'] != role:
            text += f' - role is now {person["role_type"] or "not set"}'
        options.append((person['person_id'], text))
    return options


def create(table, values):
    """Insert a row and return its new primary key."""
    names = [column.name for column in table.columns]
    query = sql.SQL(
        'insert into {table} ({columns}) values ({placeholders}) returning {key}'
    ).format(
        table=sql.Identifier(table.name),
        columns=sql.SQL(', ').join(map(sql.Identifier, names)),
        placeholders=sql.SQL(', ').join(sql.Placeholder() * len(names)),
        key=sql.Identifier(table.primary_key),
    )
    row = get_db().execute(query, [values[name] for name in names]).fetchone()
    return row[table.primary_key]


def update(table, record_id, values):
    """Update a row. Returns False if it no longer exists."""
    names = [column.name for column in table.columns]
    query = sql.SQL('update {table} set {assignments} where {key} = %s').format(
        table=sql.Identifier(table.name),
        assignments=sql.SQL(', ').join(
            sql.SQL('{} = %s').format(sql.Identifier(name)) for name in names
        ),
        key=sql.Identifier(table.primary_key),
    )
    params = [values[name] for name in names] + [record_id]
    return get_db().execute(query, params).rowcount == 1


def delete(table, record_id):
    """Delete a row. Returns False if it no longer exists."""
    query = sql.SQL('delete from {table} where {key} = %s').format(
        table=sql.Identifier(table.name),
        key=sql.Identifier(table.primary_key),
    )
    return get_db().execute(query, [record_id]).rowcount == 1
