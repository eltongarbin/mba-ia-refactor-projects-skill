import math
import re
from .errors import DomainError

CATEGORIES = {'informatica', 'moveis', 'vestuario', 'geral', 'eletronicos', 'livros'}
STATUSES = {'pendente', 'aprovado', 'enviado', 'entregue', 'cancelado'}
MAX_NAME = 200


def text(value, name, minimum=1, maximum=MAX_NAME):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise DomainError(f'{name} inválido')
    return value.strip()


def number(value, name, integer=False, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DomainError(f'{name} inválido')
    if type(value) is int and not -(2**63) <= value < 2**63:
        raise DomainError(f'{name} fora da faixa')
    if not math.isfinite(value) or value < minimum or (integer and type(value) is not int):
        raise DomainError(f'{name} inválido')
    return value


def product(data):
    category = data.get('categoria', 'geral')
    if not isinstance(category, str) or category not in CATEGORIES:
        raise DomainError('Categoria inválida')
    return (text(data.get('nome'), 'Nome', 2), text(data.get('descricao', ''), 'Descrição', 0, 2000),
            number(data.get('preco'), 'Preço'), number(data.get('estoque'), 'Estoque', True), category)


def email(value):
    value = text(value, 'Email', maximum=150).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise DomainError('Email inválido')
    return value


def password(value, minimum=8):
    # Passwords are opaque credentials: never trim or normalize them.
    if not isinstance(value, str) or not minimum <= len(value) <= 200:
        raise DomainError('Senha inválida')
    return value
