from hmac import compare_digest
from werkzeug.security import generate_password_hash, check_password_hash
from ..models import users
from ..validation import text, email, password as validate_password
from ..errors import DomainError


def get(user_id):
    result = users.find(user_id)
    if result is None:
        raise DomainError('Usuário não encontrado', 404)
    return result


def create(data):
    name = text(data.get('nome'), 'Nome')
    address = email(data.get('email'))
    password = validate_password(data.get('senha'))
    if users.by_email(address) is not None:
        raise DomainError('Email já cadastrado', 409)
    return users.create(name, address, generate_password_hash(password))


def login(data):
    address = text(data.get('email'), 'Email', maximum=150).lower()
    password = validate_password(data.get('senha'), 1)
    user = users.by_email(address)
    if user is None:
        raise DomainError('Email ou senha inválidos', 401)
    stored = user['senha']
    modern = stored.startswith(('scrypt:', 'pbkdf2:'))
    valid = check_password_hash(stored, password) if modern else compare_digest(stored.encode(), password.encode())
    if not valid:
        raise DomainError('Email ou senha inválidos', 401)
    # Transitional migration of original plaintext, only after successful verification.
    if not modern:
        users.update_hash(user['id'], generate_password_hash(password))
    return get(user['id'])
