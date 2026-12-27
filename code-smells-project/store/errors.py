import sqlite3
from werkzeug.exceptions import HTTPException


class DomainError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def register_errors(app):
    @app.errorhandler(Exception)
    def handle(error):
        if isinstance(error, DomainError):
            return {'erro': str(error), 'sucesso': False}, error.status
        if isinstance(error, HTTPException):
            return {'erro': error.name, 'sucesso': False}, error.code
        if isinstance(error, sqlite3.IntegrityError):
            return {'erro': 'Conflito de dados', 'sucesso': False}, 409
        app.logger.error('Erro interno: %s', type(error).__name__)
        return {'erro': 'Erro interno', 'sucesso': False}, 500
