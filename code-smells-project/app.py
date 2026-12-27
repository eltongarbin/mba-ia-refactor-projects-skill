"""Composition root. Importing this module never starts a server."""
import os
from flask import Flask
from flask_cors import CORS
from store.config import settings
from store.database import init_db, close_db, register_commands
from store.errors import register_errors
from store.routes import api


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(settings())
    app.config.update(overrides or {})
    if not app.config.get('SECRET_KEY'):
        raise RuntimeError('Configure SECRET_KEY')
    CORS(app, origins=app.config['CORS_ORIGINS'])
    app.register_blueprint(api)
    app.teardown_appcontext(close_db)
    register_errors(app)
    register_commands(app)
    with app.app_context():
        init_db()
    return app


if __name__ == '__main__':
    create_app().run(host=os.getenv('HOST', '127.0.0.1'), port=int(os.getenv('PORT', '5000')))
