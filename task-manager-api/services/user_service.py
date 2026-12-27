import os
import click
from database import db
from models import User, Task
from repositories import users, tasks
from validation import user_data, text, password as validate_password
from errors import DomainError
from auth import require_owner, require_privileged


def get(user_id, actor):
    require_owner(actor, user_id)
    user = users.get(user_id)
    if user is None: raise DomainError('Usuário não encontrado', 404)
    return user


def create(data):
    values = user_data(data, creating=True)
    if values.get('role', 'user') != 'user' or 'active' in values:
        raise DomainError('Cadastro público permite somente usuário comum', 403)
    if users.by_email(values['email']): raise DomainError('Email já cadastrado', 409)
    password = values.pop('password')
    user = User(**values)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def update(user_id, data, actor):
    user = get(user_id, actor)
    values = user_data(data)
    if 'role' in values or 'active' in values:
        if actor.role != 'admin': raise DomainError('Somente administrador altera privilégios', 403)
    if 'email' in values:
        existing = users.by_email(values['email'])
        if existing and existing.id != user.id: raise DomainError('Email já cadastrado', 409)
    password = values.pop('password', None)
    if password is not None: user.set_password(password)
    for key, value in values.items(): setattr(user, key, value)
    db.session.commit()
    return user


def delete(user_id, actor):
    if actor.role != 'admin': raise DomainError('Acesso negado', 403)
    user = get(user_id, actor)
    # Preserve original semantics: deleting a user deletes their tasks atomically.
    db.session.execute(db.delete(Task).where(Task.user_id == user_id))
    db.session.delete(user)
    db.session.commit()


def login(data):
    address = text(data.get('email'), 'Email', maximum=150).lower()
    password = validate_password(data.get('password'), 1)
    user = users.by_email(address)
    if user is None or not user.active or not user.check_password(password):
        raise DomainError('Credenciais inválidas', 401)
    db.session.commit()  # commits verified legacy MD5 -> scrypt upgrade
    return user


def listing(actor):
    require_privileged(actor)
    return users.with_counts()


def assigned(user_id, actor):
    get(user_id, actor)
    return tasks.list_tasks(user_id)


def register_commands(app):
    @app.cli.command('create-admin')
    @click.argument('email')
    def create_admin(email):
        password = os.environ.get('ADMIN_PASSWORD', '')
        values = user_data({'name': 'Admin', 'email': email, 'password': password}, creating=True)
        user = User(name=values['name'], email=values['email'], role='admin')
        user.set_password(values['password'])
        db.session.add(user)
        db.session.commit()
        click.echo('Administrador criado')
