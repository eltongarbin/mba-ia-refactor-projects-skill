from functools import wraps
from flask import request, current_app, g
from itsdangerous import URLSafeTimedSerializer, BadSignature
from .models import users
from .errors import DomainError


def token(user_id):
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='store-access').dumps({'id': user_id})


def require_user(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Bearer '):
            raise DomainError('Autenticação obrigatória', 401)
        try:
            payload = URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='store-access').loads(
                header[7:], max_age=current_app.config['TOKEN_MAX_AGE'])
            user = users.find(payload['id'])
        except (BadSignature, KeyError, TypeError):
            raise DomainError('Token inválido ou expirado', 401) from None
        if user is None:
            raise DomainError('Credenciais inválidas', 401)
        g.identity = user
        return function(*args, **kwargs)
    return wrapped


def require_admin(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if g.identity['tipo'] != 'admin':
            raise DomainError('Acesso negado', 403)
        return function(*args, **kwargs)
    return require_user(wrapped)


def require_owner(user_id):
    if g.identity['id'] != user_id and g.identity['tipo'] != 'admin':
        raise DomainError('Acesso negado', 403)
