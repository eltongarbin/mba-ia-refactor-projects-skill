import os
import sqlite3
import click
from flask import current_app, g
from werkzeug.security import generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS produtos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, descricao TEXT,
 preco REAL NOT NULL CHECK(preco >= 0), estoque INTEGER NOT NULL CHECK(estoque >= 0),
 categoria TEXT, ativo INTEGER DEFAULT 1, criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS usuarios (
 id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 senha TEXT NOT NULL, tipo TEXT DEFAULT 'cliente', criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS pedidos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
 status TEXT DEFAULT 'pendente', total REAL NOT NULL, criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS itens_pedido (
 id INTEGER PRIMARY KEY AUTOINCREMENT, pedido_id INTEGER NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
 produto_id INTEGER NOT NULL REFERENCES produtos(id), quantidade INTEGER NOT NULL CHECK(quantidade > 0),
 preco_unitario REAL NOT NULL);
"""


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'], timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


def init_db():
    get_db().executescript(SCHEMA)


def close_db(error=None):
    connection = g.pop('db', None)
    if connection is not None:
        connection.close()  # rolls back any unfinished unit of work


def register_commands(app):
    @app.cli.command('create-admin')
    @click.argument('email')
    def create_admin(email):
        """Provision admin; supply ADMIN_PASSWORD through environment."""
        from .validation import email as normalize_email
        email = normalize_email(email)
        from .models.users import by_email
        if by_email(email) is not None:
            raise click.ClickException('Email já cadastrado')
        password = os.environ.get('ADMIN_PASSWORD', '')
        if len(password) < 8:
            raise click.ClickException('ADMIN_PASSWORD deve ter >=8 caracteres')
        with get_db() as db:
            db.execute('INSERT INTO usuarios (nome,email,senha,tipo) VALUES (?,?,?,?)',
                       ('Admin', email, generate_password_hash(password), 'admin'))
        click.echo('Administrador criado')
