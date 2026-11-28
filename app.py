"""Application entry point."""
import os
import secrets
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from flask import Flask, render_template

import db
from routes import bp

load_dotenv(Path(__file__).with_name('.env'))


def create_app():
    app = Flask(__name__)
    # Signs the session cookie. Without SECRET_KEY, a new one is made at each start.
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or secrets.token_hex(32)

    db.init_app(app)
    app.register_blueprint(bp)

    @app.errorhandler(psycopg.Error)
    def database_error(error):
        app.logger.exception('Database error')
        return render_template('error.html'), 500

    return app


app = create_app()

if __name__ == '__main__':
    app.run()
