from functools import wraps
from flask import current_app, g, request
from itsdangerous import URLSafeTimedSerializer, BadSignature
from database import db
from models.user import User
from errors import DomainError


def issue_token(user):
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='tasks-access').dumps({'id': user.id})


def authenticated(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        value = request.headers.get('Authorization', '')
        if not value.startswith('Bearer '):
            raise DomainError('Autenticação obrigatória', 401)
        try:
            payload = URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='tasks-access').loads(
                value[7:], max_age=current_app.config['TOKEN_MAX_AGE'])
            user = db.session.get(User, payload['id'])
        except (BadSignature, KeyError, TypeError):
            raise DomainError('Token inválido ou expirado', 401) from None
        if user is None or not user.active:
            raise DomainError('Credenciais inválidas', 401)
        g.identity = user
        return function(*args, **kwargs)
    return wrapped


def privileged(user):
    return user.role in ('admin', 'manager')


def require_privileged(user):
    if not privileged(user):
        raise DomainError('Acesso negado', 403)


def require_owner(user, owner_id):
    if user.id != owner_id and not privileged(user):
        raise DomainError('Acesso negado', 403)
