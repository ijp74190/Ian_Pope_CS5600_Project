"""PostgreSQL connection handling: one connection per web request."""
import psycopg
from flask import g
from psycopg.rows import dict_row


def get_db():
    """Return this request's connection, opening it on first use.

    Connection settings come from the standard PG* environment variables
    (PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD).
    """
    if 'db' not in g:
        # autocommit: each statement is its own transaction.
        g.db = psycopg.connect(autocommit=True, row_factory=dict_row, connect_timeout=5)
    return g.db


def close_db(exception=None):
    connection = g.pop('db', None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)
