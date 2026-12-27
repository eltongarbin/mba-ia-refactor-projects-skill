"""Application factory and local entry point."""
import os
from flask import Flask
from flask_cors import CORS
from database import db
from config import settings
from errors import register_errors
from routes import register_routes


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(settings())
    app.config.update(overrides or {})
    if not app.config.get('SECRET_KEY'):
        raise RuntimeError('Configure SECRET_KEY')
    CORS(app, origins=app.config['CORS_ORIGINS'])
    db.init_app(app)
    from models import Task, User, Category  # register metadata, no server side effect
    register_routes(app)
    register_errors(app)
    from services.user_service import register_commands
    register_commands(app)
    with app.app_context():
        db.create_all()
    return app


if __name__ == '__main__':
    create_app().run(host=os.getenv('HOST', '127.0.0.1'), port=int(os.getenv('PORT', '5000')))
