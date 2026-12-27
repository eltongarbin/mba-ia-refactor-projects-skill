from flask import request
from errors import DomainError


def body():
    data = request.get_json()
    if not isinstance(data, dict): raise DomainError('Dados inválidos')
    return data
