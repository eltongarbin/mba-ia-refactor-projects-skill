import re
from datetime import datetime
from errors import DomainError
from utils.helpers import VALID_STATUSES, VALID_ROLES, MIN_PASSWORD_LENGTH


def text(value, name, minimum=1, maximum=200):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise DomainError(f'{name} inválido')
    return value.strip()


def positive_id(value):
    if type(value) is not int or not 1 <= value < 2**63:
        raise DomainError('ID inválido')
    return value


def email(value):
    result = text(value, 'Email', maximum=150).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', result):
        raise DomainError('Email inválido')
    return result


def user_data(data, creating=False):
    values = {}
    if creating or 'name' in data: values['name'] = text(data.get('name'), 'Nome', maximum=100)
    if creating or 'email' in data: values['email'] = email(data.get('email'))
    if creating or 'password' in data: values['password'] = password(data.get('password'), MIN_PASSWORD_LENGTH)
    if 'role' in data:
        if not isinstance(data['role'], str) or data['role'] not in VALID_ROLES: raise DomainError('Role inválido')
        values['role'] = data['role']
    if 'active' in data:
        if type(data['active']) is not bool: raise DomainError('Active inválido')
        values['active'] = data['active']
    return values


def task_data(data, creating=False):
    values = {}
    if creating or 'title' in data: values['title'] = text(data.get('title'), 'Título', 3)
    if 'description' in data: values['description'] = text(data['description'], 'Descrição', 0, 10000)
    if 'status' in data:
        if not isinstance(data['status'], str) or data['status'] not in VALID_STATUSES: raise DomainError('Status inválido')
        values['status'] = data['status']
    if 'priority' in data:
        if type(data['priority']) is not int or not 1 <= data['priority'] <= 5: raise DomainError('Prioridade inválida')
        values['priority'] = data['priority']
    for name in ('user_id', 'category_id'):
        if name in data: values[name] = positive_id(data[name]) if data[name] is not None else None
    if 'due_date' in data:
        if data['due_date'] is None: values['due_date'] = None
        else:
            value = text(data['due_date'], 'Data', 10, 10)
            try: values['due_date'] = datetime.strptime(value, '%Y-%m-%d')
            except ValueError: raise DomainError('Data inválida. Use YYYY-MM-DD') from None
    if 'tags' in data:
        tags = data['tags']
        if isinstance(tags, list):
            if any(not isinstance(tag, str) or ',' in tag for tag in tags): raise DomainError('Tags inválidas')
            tags = ','.join(tags)
        if tags is not None: tags = text(tags, 'Tags', 0, 500)
        values['tags'] = tags
    return values


def category_data(data, creating=False):
    values = {}
    if creating or 'name' in data: values['name'] = text(data.get('name'), 'Nome', maximum=100)
    if 'description' in data: values['description'] = text(data['description'], 'Descrição', 0, 300)
    if 'color' in data:
        if not isinstance(data['color'], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', data['color']): raise DomainError('Cor inválida')
        values['color'] = data['color']
    return values


def password(value, minimum=8):
    # Passwords are opaque credentials: never trim or normalize them.
    if not isinstance(value, str) or not minimum <= len(value) <= 200:
        raise DomainError('Senha inválida')
    return value
