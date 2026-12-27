"""User, account, and authentication use cases."""

import re

from sqlalchemy.exc import IntegrityError

from database import db
from models.user import User
from repositories import user_repository
from services.auth_service import issue_token, revoke_token, revoke_user_tokens
from services.use_case_helpers import (
    MIN_PASSWORD_LENGTH,
    _commit_error,
    _error,
    _new_password_error,
)


VALID_ROLES = {"user", "admin", "manager"}
EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9+_.-]+@[a-zA-Z0-9.-]+$")


def _is_users_email_unique_violation(error):
    original = getattr(error, "orig", None)
    if original is None:
        return False
    message = str(original).lower().replace('"', "").replace("`", "")
    return message == "unique constraint failed: users.email"


def _duplicate_email_after_integrity_error(error, email, *, exclude_user_id=None):
    db.session.rollback()
    if not email or not _is_users_email_unique_violation(error):
        return False
    try:
        existing = user_repository.find_by_email(email)
    except Exception:
        return False
    return existing is not None and existing.id != exclude_user_id


def list_users(limit, offset):
    rows, total = user_repository.list_users(limit, offset)
    result = []
    for user, task_count in rows:
        user_data = user.to_dict()
        user_data["task_count"] = task_count
        result.append(user_data)
    return result, total


def get_user(user_id, limit, offset):
    user = user_repository.get_user(user_id)
    if user is None:
        return _error("Usuário não encontrado", 404)
    tasks, tasks_total = user_repository.get_user_tasks(user_id, limit, offset)
    data = user.to_dict()
    data["tasks"] = [task.to_dict() for task in tasks]
    data["tasks_total"] = tasks_total
    data["tasks_truncated"] = offset + len(tasks) < tasks_total
    return data, 200


def create_user(data):
    if not isinstance(data, dict) or not data:
        return _error("Dados inválidos", 400)
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    role = data.get("role", "user")
    if not isinstance(name, str) or not name.strip():
        return _error("Nome é obrigatório", 400)
    if not isinstance(email, str) or not email:
        return _error("Email é obrigatório", 400)
    if not EMAIL_PATTERN.fullmatch(email):
        return _error("Email inválido", 400)
    if not isinstance(password, str) or not password:
        return _error("Senha é obrigatória", 400)
    password_error = _new_password_error(password)
    if password_error:
        return _error(password_error, 400)
    if not isinstance(role, str) or role not in VALID_ROLES:
        return _error("Role inválido", 400)
    if role != "user":
        return _error("Não é permitido atribuir papel privilegiado", 403)
    if user_repository.find_by_email(email):
        return _error("Email já cadastrado", 409)

    user = User(name=name.strip(), email=email)
    user.set_password(password)
    user.role = "user"
    try:
        user_repository.add_user(user)
        db.session.commit()
        return user.to_dict(), 201
    except IntegrityError as error:
        if _duplicate_email_after_integrity_error(error, email):
            return _error("Email já cadastrado", 409)
        return _error("Erro ao criar usuário", 500)
    except Exception:
        return _commit_error("Erro ao criar usuário")


def update_user(user_id, data):
    user = user_repository.get_user(user_id)
    if user is None:
        return _error("Usuário não encontrado", 404)
    if not isinstance(data, dict) or not data:
        return _error("Dados inválidos", 400)

    changes = {}
    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            return _error("Nome inválido", 400)
        changes["name"] = data["name"].strip()
    if "email" in data:
        email = data["email"]
        if not isinstance(email, str) or not EMAIL_PATTERN.fullmatch(email):
            return _error("Email inválido", 400)
        existing = user_repository.find_by_email(email)
        if existing and existing.id != user_id:
            return _error("Email já cadastrado", 409)
        changes["email"] = email
    if "password" in data:
        password = data["password"]
        password_error = _new_password_error(password)
        if password_error:
            return _error(password_error, 400)
        changes["password"] = password
    if "role" in data:
        role = data["role"]
        if not isinstance(role, str) or role not in VALID_ROLES:
            return _error("Role inválido", 400)
        changes["role"] = role
    if "active" in data:
        if not isinstance(data["active"], bool):
            return _error("Status active inválido", 400)
        changes["active"] = data["active"]
    if not changes:
        return _error("Dados inválidos", 400)

    sensitive_change = any(field in changes for field in ("password", "role", "active"))
    user_repository.apply_user_changes(user, changes)
    try:
        if sensitive_change:
            revoke_user_tokens(user.id)
        db.session.commit()
        return user.to_dict(), 200
    except IntegrityError as error:
        email = changes.get("email")
        if _duplicate_email_after_integrity_error(error, email, exclude_user_id=user_id):
            return _error("Email já cadastrado", 409)
        return _error("Erro ao atualizar", 500)
    except Exception:
        return _commit_error("Erro ao atualizar")


def delete_user(user_id):
    user = user_repository.get_user(user_id)
    if user is None:
        return _error("Usuário não encontrado", 404)
    try:
        user_repository.delete_user_and_owned_data(user_id, user)
        db.session.commit()
        return {"message": "Usuário deletado com sucesso"}, 200
    except Exception:
        return _commit_error("Erro ao deletar")


def get_user_tasks(user_id, limit, offset):
    if user_repository.get_user(user_id) is None:
        return _error("Usuário não encontrado", 404)
    tasks, total = user_repository.get_user_tasks(user_id, limit, offset)
    result = []
    for task in tasks:
        item = task.to_dict()
        item["overdue"] = task.is_overdue()
        result.append(item)
    return result, total, 200


def login(data):
    if not isinstance(data, dict) or not data:
        return _error("Dados inválidos", 400)
    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not email or not isinstance(password, str) or not password:
        return _error("Email e senha são obrigatórios", 400)
    user = user_repository.find_by_email(email)
    if user is None or not user.check_password(password):
        return _error("Credenciais inválidas", 401)
    if not user.active:
        return _error("Credenciais inválidas", 401)
    if user.password_needs_rehash():
        user.set_password(password)
        try:
            db.session.commit()
        except Exception:
            return _commit_error("Erro ao atualizar credencial")
    try:
        raw_token = issue_token(user.id)
    except Exception:
        return _commit_error("Erro ao criar sessão")
    return {
        "message": "Login realizado com sucesso",
        "token": raw_token,
        "token_type": "Bearer",
        "user": user.to_dict(),
    }, 200


def logout(token_id):
    try:
        if not revoke_token(token_id):
            return _error("Token inválido", 401)
        return {"message": "Logout realizado com sucesso"}, 200
    except Exception:
        return _commit_error("Erro ao encerrar sessão")
