# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

A mock EMR (electronic medical record) system for a CS 5600 Advanced Database Systems course project (Fall 2026). Stack: Python, Flask, and PostgreSQL.
The application must interact with the a local postgres database using parameterized queries
Database structure and sample data can be found in 'database/'
The project must be able to find, display, create, update, and delete data

## Commands (Windows, local `.venv`)

```powershell
.venv\Scripts\Activate.ps1          # activate the virtualenv
pip install -r requirements.txt     # install dependencies
python app.py                       # run the dev server at http://127.0.0.1:5000
```

The `flask --app app ...` CLI fails with `No module named 'db'` while an empty `__init__.py` exists in the project root, because Flask then imports the folder as a package. There is no test suite or linter config.

## Architecture

Server-rendered Flask app using psycopg 3 directly (no ORM).

- `app.py` loads `.env`, builds the app and shows `error.html` for unhandled database errors.
- `db.py` opens one autocommit connection per request from the standard `PG*` environment variables.
- `models.py` describes each table in `TABLES` and holds the only SQL. All pages are generic over these definitions.
- `static/datepicker.js` (plain JavaScript, no dependencies) adds the calendar to inputs that have a `data-picker` attribute. It writes `MM/DD/YYYY` or `MM/DD/YYYY HH:MM AM/PM`, which `validation.py` must keep accepting.
- `validation.py` checks and converts form input (drop-down values, typed dates, two-decimal amounts). Rules that compare fields within a record are in its `RECORD_RULES`. `database/emr_constraints.sql` enforces the same rules in Postgres (check constraints, plus a trigger for encounter roles), so change both together.
- Lists are paged: `models.search` and `models.children` return a `Page` of `PAGE_SIZE` rows, fetched with `limit`/`offset` after a count. The list page uses `?page=N`; each related list on a detail page uses `?<foreign key column>_page=N`. The `pager` macro builds the links with `page_url`, which keeps the other query parameters.
- `routes.py` has one set of list/search, view, create, edit and delete routes at `/<table_name>/...`, and checks a CSRF token on every POST (new forms need the `csrf_token` hidden field).

A schema change in `database/emr_tables.sql` must be mirrored in `TABLES`. `database/emr_indexes.sql` indexes the foreign key columns. `database/demo_data.py` adds a large set of demo data and must follow the rules in `emr_constraints.sql`.

Values always go to Postgres as `%s` parameters. Table and column names come only from `TABLES`, composed with `psycopg.sql.Identifier`. Never build SQL by formatting user input into a string.

## Notes

- `.gitignore` excludes `.venv/`, `.idea/` (PyCharm) and `.env` files. Keep Postgres credentials in `.env`, not in code.
