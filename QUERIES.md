# Queries in the Mock EMR

This document lists every query the application can run: where it lives in the code, which
page or button runs it, and how it works. The SQL examples are the real statements the app
sends to Postgres, with line breaks added so they are easier to read.

## Contents

1. [How queries are built](#how-queries-are-built)
2. [Which page runs which queries](#which-page-runs-which-queries)
3. [Application queries](#application-queries)
   - [Shared pieces: the select list and person names](#shared-pieces-the-select-list-and-person-names)
   - [Count and page (`_fetch_page`)](#count-and-page-_fetch_page)
   - [Find: list and search (`search`)](#find-list-and-search-search)
   - [Display: one record (`get`)](#display-one-record-get)
   - [Display: records above (`parents`)](#display-records-above-parents)
   - [Display: records below (`children`)](#display-records-below-children)
   - [Display: account balance (`account_balance`)](#display-account-balance-account_balance)
   - [Form drop-downs: people by role (`people_options`)](#form-drop-downs-people-by-role-people_options)
   - [Create (`create`)](#create-create)
   - [Update (`update`)](#update-update)
   - [Delete (`delete`)](#delete-delete)
4. [Database scripts](#database-scripts)
5. [The encounter role trigger](#the-encounter-role-trigger)
6. [Demo data script](#demo-data-script)

## How queries are built

All application SQL is in **`models.py`**. The web pages in `routes.py` call these functions
and never write SQL themselves. `db.py` opens one database connection per web request in
autocommit mode, so each statement is its own transaction.

The queries are generic: one function serves all four tables. A function reads the table's
definition in `TABLES` (at the top of `models.py`) to find the table name, primary key and
columns, then builds the statement with psycopg's `sql` module:

- **Values** (what the user typed, IDs from the URL, page sizes) are never put into the SQL
  text. They appear as `%s` placeholders and are sent separately as parameters, so Postgres
  never reads them as SQL. This prevents SQL injection.
- **Table and column names** cannot be parameters. They come only from `TABLES`, never from
  the user, and `sql.Identifier` puts them in double quotes (for example `"encounter"`).

For example, viewing encounter 5 sends this statement with the parameter list `[5]`:

```sql
select "encounter_id", ... from "encounter" where "encounter_id" = %s
```

## Which page runs which queries

| Page or action | URL | Route in `routes.py` | Queries in `models.py` |
|---|---|---|---|
| List or search a table | `GET /<table>` | `list_records` | `search` (one count + one page of rows) |
| View one record | `GET /<table>/<id>` | `view_record` | `get`, `parents`, `children`, and `account_balance` on account pages |
| New record form | `GET /<table>/new` | `create_record` | `people_options` for each person drop-down (encounters only) |
| Save a new record | `POST /<table>/new` | `create_record` | `people_options`, then `create` |
| Edit form | `GET /<table>/<id>/edit` | `edit_record` | `get`, `people_options` |
| Save an edit | `POST /<table>/<id>/edit` | `edit_record` | `get`, `people_options`, then `update` |
| Delete button | `POST /<table>/<id>/delete` | `delete_record` | `delete` |

Before `create` or `update` runs, `validation.py` checks the form values (required fields,
allowed choices, dates, amounts and the rules in `RECORD_RULES`). If a value breaks a rule,
the query is not sent and the form shows a message.

## Application queries

### Shared pieces: the select list and person names

**Where:** `_select` and `_PERSON_NAME` in `models.py`. These are not run on their own; the
read queries below start with them.

`_select(table)` builds `select <every column> from <table>`. Encounters hold two people
(patient and physician), so for those columns it also adds a *scalar subquery* that looks up
the person's name:

```sql
select "encounter_id", "patient_id", "enc_st_dt_tm", "enc_end_dt_tm",
       "encounter_type", "type_of_service", "physician_id",
       (select coalesce(nullif(concat_ws(', ', nullif(last_name, ''), nullif(first_name, '')), ''), 'Unnamed')
          from person
         where person.person_id = "encounter"."patient_id") as "patient_id_name",
       (select coalesce(nullif(concat_ws(', ', nullif(last_name, ''), nullif(first_name, '')), ''), 'Unnamed')
          from person
         where person.person_id = "encounter"."physician_id") as "physician_id_name"
from "encounter"
```

How the name expression works, from the inside out:

1. `nullif(last_name, '')` turns an empty name into null.
2. `concat_ws(', ', last, first)` joins the parts with `, ` and skips nulls, giving
   `Cannon, Beaty`, or just `Cannon` if there is no first name.
3. The outer `nullif(..., '')` and `coalesce(..., 'Unnamed')` show `Unnamed` when both parts
   are missing.

The subquery runs once for each row returned. Because lists only return one page of rows (see
below), that is at most 25 lookups, each on the `person` primary key.

### Count and page (`_fetch_page`)

**Where:** `_fetch_page` in `models.py`. Used by `search` and `children`.

**How it works:** lists show 25 rows per page (`PAGE_SIZE`). Instead of loading every row,
it runs two queries:

```sql
-- 1. How many rows match? Used for "Showing 26–50 of 281" and the number of pages.
select count(*) as total from "account" <where clause>

-- 2. Only the rows for the requested page.
select "account_id", "encounter_id", "carrier", "health_plan", "bill_status", "bill_posted_date"
from "account" <where clause>
order by "account_id"
limit %s offset %s
```

- `order by` the primary key gives a fixed order, so page 2 always continues where page 1 ended.
- `limit %s` is the page size (25) and `offset %s` is how many rows to skip:
  `(page number - 1) × 25`. Page 3 skips 50 rows and returns rows 51–75.
- The page number comes from the URL (`?page=3`). Before the second query, it is clamped
  between 1 and the last page, so `?page=999` shows the last page instead of an empty one.

### Find: list and search (`search`)

**Where:** `search` in `models.py`. **Runs on:** the list page for each table, for example
`/encounter`, and when the Search button is pressed (`/encounter?q=Smith&column=`).

**How it works:**

- **No search term:** there is no `where` clause, so the page shows every record, 25 at a time.
- **With a term:** the term is wrapped in `%` wildcards (`Smith` becomes `%Smith%`) and
  compared with `ilike`, a case-insensitive pattern match. It finds rows where the column
  *contains* the term anywhere.
- **One column or all columns:** the drop-down next to the search box picks a column. With
  "All columns", the conditions for every column are joined with `or`, so a row matches if any
  column matches.
- **Non-text columns** (IDs, dates, amounts) are cast to text with `::text`, so searching `2026`
  finds dates in 2026 and searching `250` finds amount `250.82`.
- **Person columns** (Patient, Physician) are searched by name, not ID, using an `exists`
  subquery. This matches either the `Last, First` form shown on the page or `First Last`.
- **Literal `%` and `_`:** in `ilike` these are wildcards. `_escape_like` puts a backslash in
  front of them, so a search for `50%` finds the text `50%` and does not treat `%` as "anything".

Example: searching encounters for `Smith` in all columns. Every `%s` is the parameter
`'%Smith%'`; the last two are the page size and offset.

```sql
select <encounter columns and names, as above>
from "encounter"
where "encounter_id"::text ilike %s
   or exists (select 1 from person
               where person.person_id = "encounter"."patient_id"
                 and (<Last, First name> ilike %s
                      or concat_ws(' ', first_name, last_name) ilike %s))
   or "enc_st_dt_tm"::text ilike %s
   or "enc_end_dt_tm"::text ilike %s
   or "encounter_type"::text ilike %s
   or "type_of_service"::text ilike %s
   or exists (select 1 from person
               where person.person_id = "encounter"."physician_id"
                 and (<Last, First name> ilike %s
                      or concat_ws(' ', first_name, last_name) ilike %s))
order by "encounter_id"
limit %s offset %s
```

Example: searching only the Transaction Type column for `Payment`:

```sql
select count(*) as total from "transactions" where "transaction_type"::text ilike %s
-- parameters: ['%Payment%']

select "transaction_id", "account_id", "post_date", "procedure",
       "transaction_type", "transaction_amount", "denial_code"
from "transactions"
where "transaction_type"::text ilike %s
order by "transaction_id"
limit %s offset %s
-- parameters: ['%Payment%', 25, 0]
```

### Display: one record (`get`)

**Where:** `get` in `models.py`. **Runs on:** the detail page (`/encounter/5`), the edit form,
and from `parents` below.

**How it works:** selects the one row whose primary key equals the ID in the URL. It returns
nothing if there is no such row, and the page then shows "Not Found".

```sql
select <encounter columns and names, as above>
from "encounter"
where "encounter_id" = %s
-- parameters: [5]
```

### Display: records above (`parents`)

**Where:** `parents` in `models.py`. **Runs on:** every detail page.

**How it works:** it has no SQL of its own. It follows each foreign key upward by calling
`get` on the record it points to, then repeats for that record. On a transaction page this
gives the information cards shown side by side:

1. transaction → its **account** (`get` on `account` with `account_id`)
2. account → its **encounter** (`get` on `encounter` with `encounter_id`)
3. encounter → its **patient** and **physician** (`get` on `person`, twice)

So a transaction page runs four `get` queries here, each a primary key lookup.

### Display: records below (`children`)

**Where:** `children` in `models.py`. **Runs on:** every detail page.

**How it works:** looks through `TABLES` for every foreign key that points at this table,
and runs one paged query (with `_fetch_page`) for each. The tables below each record:

| Detail page | Lists shown | Filter |
|---|---|---|
| Person | Encounters as Patient, Encounters as Physician | `patient_id = %s`, `physician_id = %s` |
| Encounter | Accounts | `encounter_id = %s` |
| Account | Transactions | `account_id = %s` |
| Transaction | none | |

Example: the transactions on account 5:

```sql
select count(*) as total from "transactions" where "account_id" = %s
-- parameters: [5]

select "transaction_id", "account_id", "post_date", "procedure",
       "transaction_type", "transaction_amount", "denial_code"
from "transactions"
where "account_id" = %s
order by "transaction_id"
limit %s offset %s
-- parameters: [5, 25, 0]
```

Each list has its own page number in the URL, named after its foreign key column, for example
`/person/96?physician_id_page=2`. The indexes in `database/emr_indexes.sql` let Postgres find
these rows without reading the whole table.

### Display: account balance (`account_balance`)

**Where:** `account_balance` in `models.py`. **Runs on:** account detail pages only (called
from `view_record`).

**How it works:** adds up the amounts of all the account's transactions, not just the 25 on
the current page. Charges are positive and payments are negative, so the sum is what is
still owed.

```sql
select coalesce(sum(transaction_amount), 0) as balance
from transactions
where account_id = %s
```

`sum` is an aggregate: it reads every matching row and returns one number. With no
transactions it returns null, which `coalesce` turns into `0`.

### Form drop-downs: people by role (`people_options`)

**Where:** `people_options` in `models.py`. **Runs on:** the new and edit encounter forms,
once for the Patient drop-down and once for the Physician drop-down.

**How it works:** loads everyone with the given role, in name order, to fill the drop-down.

```sql
select "person_id", "first_name", "last_name", "dob", "role_type"
from "person"
where role_type = %s or person_id = %s
order by last_name, first_name, person_id
-- parameters: ['Physician', <person already on this encounter, or null>]
```

- The first parameter is the role, `Patient` or `Physician`.
- `or person_id = %s` keeps the person already saved on the encounter being edited, even if
  their role has changed since, so saving the form does not silently remove them. On a new
  form this parameter is null, and `person_id = null` never matches.
- `order by ..., person_id` sorts people who share a name in a fixed order.

### Create (`create`)

**Where:** `create` in `models.py`. **Runs on:** the Save button on a "New ..." form.

**How it works:** inserts one row with a value for every column except the primary key.
Postgres fills in the primary key itself (`bigserial`), and `returning` sends the new ID back
so the app can open the new record's page.

```sql
insert into "transactions"
    ("account_id", "post_date", "procedure", "transaction_type", "transaction_amount", "denial_code")
values (%s, %s, %s, %s, %s, %s)
returning "transaction_id"
-- parameters: the six form values, in column order; blank fields are sent as null
```

If the database rejects the row (for example a check constraint fails), the form is shown
again with the database's message.

### Update (`update`)

**Where:** `update` in `models.py`. **Runs on:** the Save button on an Edit form.

**How it works:** sets every column (except the primary key) to the submitted values, on the
one row with the given ID.

```sql
update "transactions"
set "account_id" = %s, "post_date" = %s, "procedure" = %s,
    "transaction_type" = %s, "transaction_amount" = %s, "denial_code" = %s
where "transaction_id" = %s
-- parameters: the six form values, then the transaction ID
```

The app checks how many rows changed (`rowcount`). If it is 0, someone deleted the record
after the form was opened, and the app shows "Not Found".

### Delete (`delete`)

**Where:** `delete` in `models.py`. **Runs on:** the Delete button on a list or detail page.

**How it works:** deletes the one row with the given ID.

```sql
delete from "transactions" where "transaction_id" = %s
```

A record that other records point to cannot be deleted. For example, an account that still
has transactions breaks a foreign key. Postgres refuses the delete, and the app shows
"cannot be deleted because other records refer to it. Delete those first." As with `update`,
a `rowcount` of 0 means the record was already gone.

## Database scripts

These files in `database/` are run once with `psql` when the database is set up (see the
README). They are not run by the web app.

| File | What it does |
|---|---|
| `emr_tables.sql` | `create table` for `person`, `encounter`, `account` and `transactions`, with primary keys (`bigserial`) and foreign keys (`references`). |
| `emr_constraints.sql` | `alter table` statements that add the rules, one per statement, grouped by table, then the encounter role trigger. |
| `emr_indexes.sql` | `create index if not exists` on the four foreign key columns. |
| `sample_data.sql` | A few `insert` statements with the original sample rows. |

The rules in `emr_constraints.sql`:

| Table | Constraint | Rule |
|---|---|---|
| person | `role_type set not null`, `person_role_type_allowed` | A role is required and must be Physician, Patient or Other. |
| person | `person_dob_not_future` | `dob <= current_date`. |
| encounter | `encounter_end_after_start` | `enc_end_dt_tm >= enc_st_dt_tm`. |
| account | `bill_status set not null`, `account_bill_status_allowed` | A status is required and must be one of the five allowed values. |
| account | `account_posted_date_matches_status` | `(bill_status = 'Unbilled') = (bill_posted_date is null)`: a posted date exactly when the account has been billed. |
| transactions | `transaction_type set not null`, `transactions_type_allowed` | A type is required and must be Charge, Payment, Denial or Reversal. |
| transactions | `transaction_amount set not null`, `transactions_amount_two_decimals` | An amount is required, with at most two decimal places, and cannot be `NaN` or infinity. |
| transactions | `transactions_denial_code` | `(transaction_type = 'Denial') = (denial_code is not null)`: denials have a code, and nothing else does. |

A `check` constraint passes when its expression is true or null. That is why the encounter
rule allows an encounter with no end time: comparing to null gives null, not false.

`validation.py` checks the same rules before the app sends a query, so the user sees a clear
message instead of a database error. The database constraints still protect the data if rows
are changed some other way, such as directly in `psql`.

## The encounter role trigger

**Where:** the end of `database/emr_constraints.sql`: function `check_encounter_roles` and
trigger `encounter_roles`. **Runs on:** every insert or update of an encounter, including
ones from the app's `create` and `update`.

**Why a trigger:** the rule "the patient must be a person whose role is Patient" depends on
another table (`person`), and a `check` constraint can only look at the row being saved.

**How it works:** before the row is saved, the function runs this lookup for the patient:

```sql
perform 1 from person
where person_id = new.patient_id and role_type = 'Patient' for share;
```

- `new` is the encounter row about to be saved.
- `perform` runs the query and throws away the result. Afterwards `found` says whether a row
  matched. If not, the function raises an error with code `check_violation`, which stops the
  insert or update.
- `for share` locks the matched person row until the transaction ends, so another session
  cannot change that person's role at the same moment.
- The physician gets the same check with `role_type = 'Physician'`, but only when
  `physician_id` is not null, because the physician is optional.
- On an update, each check only runs if that ID changed (`is distinct from old...`). An
  existing encounter therefore stays valid if someone's role changes later.

## Demo data script

**Where:** `database/demo_data.py`. Run once by hand with `python database\demo_data.py`;
the app never runs it.

**How it works:** it creates made-up people, 200 encounters, one or two accounts per encounter
and their transactions. It uses one `insert ... returning <id>` per row, the same way as the
app's `create`:

```sql
insert into encounter (patient_id, enc_st_dt_tm, enc_end_dt_tm, encounter_type, type_of_service, physician_id)
values (%s, %s, %s, %s, %s, %s)
returning encounter_id
```

Each new ID is used as the foreign key of the rows below it (encounter → account →
transactions). All the inserts run in one transaction, so if any row breaks a constraint,
nothing is saved.
