# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

A mock EMR (electronic medical record) system for a CS 5600 Advanced Database Systems course project (Fall 2026). Stack: Python, Flask, and PostgreSQL.

## Status

The project is at the scaffold stage. `app.py` holds only a Flask "Hello World" route. `db.py`, `models.py`, `routes.py` and `__init__.py` exist but are empty, and `static/` and `templates/` are empty. The intended split is:

- `db.py`: the PostgreSQL connection and session setup
- `models.py`: the EMR data models and schema
- `routes.py`: the Flask view functions, which should move out of `app.py`
- `templates/` and `static/`: Jinja2 templates and front-end assets

There is no `requirements.txt`, no Postgres driver, no test suite and no linter config yet. The local `.venv` has only Flask 3.1 and its dependencies. When you add a dependency, also create or update `requirements.txt`.

## Commands (Windows, local `.venv`)

```powershell
.venv\Scripts\Activate.ps1          # activate the virtualenv
pip install flask                   # install dependencies (only Flask is used so far)
python app.py                       # run the dev server at http://127.0.0.1:5000
flask --app app run --debug         # run with auto-reload
```

## Notes

- `.gitignore` excludes `.venv/`, `.idea/` (PyCharm) and `.env` files. Keep Postgres credentials in `.env`, not in code.
