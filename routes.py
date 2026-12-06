"""Web pages for listing, searching, creating, updating and deleting records."""
import secrets
from datetime import date, datetime

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

import models
from validation import check_values

bp = Blueprint('emr', __name__)

# Errors caused by what the user entered, as opposed to a broken database.
INPUT_ERRORS = (psycopg.DataError, psycopg.IntegrityError)


def csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(16)
    return session['csrf_token']


@bp.before_request
def check_csrf():
    """Reject form posts that did not come from this application's pages."""
    if request.method == 'POST':
        expected = session.get('csrf_token', '')
        received = request.form.get('csrf_token', '')
        if not expected or not secrets.compare_digest(expected.encode(), received.encode()):
            abort(400, 'The form has expired. Reload the page and try again.')


def page_url(param, number, anchor=None):
    """Return this page's address showing page `number` of a paged list.

    param is the query parameter holding the page number. The other query
    parameters, such as the search term, are kept.
    """
    # Names starting with _ are url_for options (such as _external), not parameters.
    args = {key: value for key, value in request.args.items() if not key.startswith('_')}
    args[param] = number
    if number == 1:
        del args[param]  # the first page is the default
    args.update(request.view_args)
    return url_for(request.endpoint, _anchor=anchor, **args)


@bp.app_context_processor
def template_globals():
    return {'tables': models.TABLES, 'csrf_token': csrf_token, 'page_url': page_url}


def find_table(table_name):
    table = models.TABLES.get(table_name)
    if table is None:
        abort(404)
    return table


def read_form(table):
    """Collect the submitted values, storing blank fields as NULL."""
    return {c.name: request.form.get(c.name, '').strip() or None for c in table.columns}


def name_options(table, record=None):
    """Return the entries for each name drop-down, as {column name: options}."""
    return {c.name: models.people_options(c.role, record[c.name] if record else None)
            for c in table.columns if c.role}


def origin_url():
    """Return the detail page an add or delete was started from, or None.

    The address is built from a known table name and an integer ID, so the query
    string cannot redirect the user to another site.
    """
    table_name = request.args.get('from_table')
    record_id = request.args.get('from_id', type=int)
    if table_name in models.TABLES and record_id is not None:
        return url_for('.view_record', table_name=table_name, record_id=record_id)
    return None


def to_form_values(record):
    """Format database values the way the form fields show them."""
    def text(value):
        if isinstance(value, datetime):  # test first: a datetime is also a date
            # Show seconds only if there are some, so that saving keeps them.
            return value.strftime(
                '%m/%d/%Y %I:%M:%S %p' if value.second else '%m/%d/%Y %I:%M %p')
        if isinstance(value, date):
            return value.strftime('%m/%d/%Y')
        return value

    return {name: text(value) for name, value in record.items()}


@bp.get('/')
def index():
    return render_template('index.html')


@bp.get('/<table_name>')
def list_records(table_name):
    table = find_table(table_name)
    term = request.args.get('q', '').strip()
    column = request.args.get('column', '')
    number = request.args.get('page', 1, type=int)
    try:
        page = models.search(table, term, column, number)
    except psycopg.DataError as error:
        flash(f'Search failed: {error.diag.message_primary or error}', 'error')
        page = models.Page([], 1, 0)
    return render_template('list.html', table=table, page=page, term=term, column=column)


@bp.get('/<table_name>/<int:record_id>')
def view_record(table_name, record_id):
    table = find_table(table_name)
    record = models.get(table, record_id)
    if record is None:
        abort(404)
    # Each list of related records has its own page number, e.g. ?account_id_page=2.
    pages = {key.removesuffix('_page'): request.args.get(key, 1, type=int)
             for key in request.args if key.endswith('_page')}
    # Extra (label, value) rows shown with the record's own fields.
    extra = []
    if table.name == 'account':
        extra.append(('Balance', '{:.2f}'.format(models.account_balance(record_id))))
    return render_template('detail.html', table=table, record=record, extra=extra,
                           parents=models.parents(table, record),
                           children=models.children(table, record_id, pages))


@bp.route('/<table_name>/new', methods=['GET', 'POST'])
def create_record(table_name):
    table = find_table(table_name)
    origin = origin_url()
    # Links to parent records, filled in by the detail page the user came from.
    preset = {c.name: request.args[c.name] for c in table.columns
              if c.references and c.name in request.args}
    people = name_options(table)
    # A preset name drop-down offers only that person. If they do not have the
    # right role, ignore the preset and offer everyone who does.
    for name in preset.keys() & people.keys():
        match = [option for option in people[name] if str(option[0]) == preset[name]]
        if match:
            people[name] = match
        else:
            del preset[name]
    values = preset
    if request.method == 'POST':
        values = read_form(table)
        checked, problem = check_values(table, values, people)
        if problem:
            flash(f'Could not save: {problem}', 'error')
        else:
            try:
                record_id = models.create(table, checked)
            except INPUT_ERRORS as error:
                flash(f'Could not save: {error.diag.message_primary or error}', 'error')
            else:
                flash(f'{table.label} {record_id} created.', 'success')
                return redirect(origin or url_for(
                    '.view_record', table_name=table.name, record_id=record_id))
    return render_template(
        'form.html', table=table, values=values, record_id=None, preset=preset,
        people=people,
        cancel_url=origin or url_for('.list_records', table_name=table.name))


@bp.route('/<table_name>/<int:record_id>/edit', methods=['GET', 'POST'])
def edit_record(table_name, record_id):
    table = find_table(table_name)
    record = models.get(table, record_id)
    if record is None:
        abort(404)
    people = name_options(table, record)
    if request.method == 'POST':
        values = read_form(table)
        checked, problem = check_values(table, values, people)
        if problem:
            flash(f'Could not save: {problem}', 'error')
        else:
            try:
                updated = models.update(table, record_id, checked)
            except INPUT_ERRORS as error:
                flash(f'Could not save: {error.diag.message_primary or error}', 'error')
            else:
                if not updated:
                    abort(404)
                flash(f'{table.label} {record_id} updated.', 'success')
                return redirect(url_for(
                    '.view_record', table_name=table.name, record_id=record_id))
    else:
        values = to_form_values(record)
    return render_template(
        'form.html', table=table, values=values, record_id=record_id, preset={},
        people=people,
        cancel_url=url_for('.view_record', table_name=table.name, record_id=record_id))


@bp.post('/<table_name>/<int:record_id>/delete')
def delete_record(table_name, record_id):
    table = find_table(table_name)
    try:
        deleted = models.delete(table, record_id)
    except psycopg.errors.ForeignKeyViolation:
        flash(f'{table.label} {record_id} cannot be deleted because other records refer to it. '
              'Delete those first.', 'error')
    else:
        if not deleted:
            abort(404)
        flash(f'{table.label} {record_id} deleted.', 'success')
    return redirect(origin_url() or url_for('.list_records', table_name=table.name))
