from werkzeug.exceptions import HTTPException
from sqlalchemy.exc import IntegrityError
from database import db


class DomainError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def register_errors(app):
    @app.errorhandler(Exception)
    def handle(error):
        db.session.rollback()
        if isinstance(error, DomainError):
            return {'error': str(error)}, error.status
        if isinstance(error, HTTPException):
            return {'error': error.name}, error.code
        if isinstance(error, IntegrityError):
            return {'error': 'Conflito de dados'}, 409
        app.logger.error('Erro interno: %s', type(error).__name__)
        return {'error': 'Erro interno'}, 500
