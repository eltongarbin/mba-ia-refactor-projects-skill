"""Small helpers shared by use-case services."""

from database import db


MIN_PASSWORD_LENGTH = 12


def _error(message, status):
    return {"error": message}, status


def _commit_error(message):
    db.session.rollback()
    return _error(message, 500)


def _new_password_error(password):
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return f"Senha deve ter no mínimo {MIN_PASSWORD_LENGTH} caracteres"
    return None


def _coerce_integer(value, *, minimum=None, maximum=None):
    if isinstance(value, bool):
        return None
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if isinstance(value, float) and value != result:
        return None
    if isinstance(value, str) and value.strip() != str(result):
        return None
    if minimum is not None and result < minimum:
        return None
    if maximum is not None and result > maximum:
        return None
    return result
