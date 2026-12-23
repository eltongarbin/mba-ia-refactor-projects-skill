"""Flask application composition and local development entry point."""

import os
from datetime import datetime

from flask import Flask, jsonify
from flask_cors import CORS

from database import db
from routes.auth import require_auth
from routes.report_routes import report_bp
from routes.task_routes import task_bp
from routes.user_routes import user_bp


def _int_from_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError, OverflowError):
        return default


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URI", "sqlite:///tasks.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        DEFAULT_PAGE_SIZE=_int_from_env("DEFAULT_PAGE_SIZE", 50),
        MAX_PAGE_SIZE=_int_from_env("MAX_PAGE_SIZE", 100),
        AUTH_TOKEN_TTL_SECONDS=max(1, _int_from_env("AUTH_TOKEN_TTL_SECONDS", 3600)),
    )
    if config:
        app.config.update(config)

    db.init_app(app)
    CORS(app)

    app.register_blueprint(task_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(report_bp)

    @app.get("/health")
    def health():
        return jsonify({"status": "healthy", "timestamp": datetime.utcnow().isoformat()})

    @app.get("/")
    @require_auth
    def index():
        return jsonify({"message": "Task Manager API", "version": "1.0.0"})

    @app.cli.command("init-db")
    def initialize_database():
        """Create missing tables in the configured database explicitly."""
        with app.app_context():
            db.create_all()
        print("Database schema initialized")

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        debug=os.environ.get("FLASK_DEBUG", "false").strip().lower() in {"1", "true", "yes"},
        host=os.environ.get("FLASK_HOST", "127.0.0.1"),
        port=_int_from_env("FLASK_PORT", 5000),
    )
