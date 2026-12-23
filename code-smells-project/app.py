"""Flask application factory and process entry point."""

import os

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

import database
from routes import api


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.environ.get(
            "DATABASE_PATH", os.path.join(os.path.dirname(__file__), "loja.db")
        ),
        DATABASE_URI=False,
        DATABASE_TIMEOUT=5.0,
        AUTH_TOKEN_TTL_SECONDS=3600,
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY"),
        DEBUG=os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true"),
        INITIALIZE_DATABASE=False,
    )
    if config:
        app.config.update(config)

    CORS(app)
    database.init_app(app)
    app.register_blueprint(api)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("Unhandled API request error")
        return jsonify({"erro": "Erro interno do servidor"}), 500

    if app.config["INITIALIZE_DATABASE"]:
        with app.app_context():
            database.init_db()

    @app.cli.command("init-db")
    def initialize_database():
        """Create missing tables in the explicitly configured database."""
        with app.app_context():
            database.init_db()
        print("Database schema initialized")

    return app


if __name__ == "__main__":
    application = create_app()
    print("API da Loja disponível em http://127.0.0.1:5000")
    application.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=application.config["DEBUG"],
    )
