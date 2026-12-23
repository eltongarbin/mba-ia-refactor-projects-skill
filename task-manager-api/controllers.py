"""Application use cases for tasks, users, categories, and reports."""

import re
from datetime import datetime, timedelta

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import joinedload

from database import db
from models.auth_token import AuthToken
from models.category import Category
from models.task import Task
from models.user import User
from services.auth_service import issue_token, revoke_token, revoke_user_tokens

VALID_STATUSES = {"pending", "in_progress", "done", "cancelled"}
VALID_ROLES = {"user", "admin", "manager"}
EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9+_.-]+@[a-zA-Z0-9.-]+$")


def _error(message, status):
    return {"error": message}, status


def _commit_error(message):
    db.session.rollback()
    return _error(message, 500)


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


def _parse_task_payload(data, *, partial):
    if not isinstance(data, dict) or (not partial and not data):
        return None, "Dados inválidos"

    values = {}
    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or len(title.strip()) < 3:
            return None, "Título muito curto"
        if len(title.strip()) > 200:
            return None, "Título muito longo"
        values["title"] = title.strip()
    elif not partial:
        return None, "Título é obrigatório"

    if "description" in data:
        if data["description"] is not None and not isinstance(data["description"], str):
            return None, "Descrição inválida"
        values["description"] = data["description"]
    elif not partial:
        values["description"] = ""

    if "status" in data:
        if not isinstance(data["status"], str) or data["status"] not in VALID_STATUSES:
            return None, "Status inválido"
        values["status"] = data["status"]
    elif not partial:
        values["status"] = "pending"

    if "priority" in data:
        priority = _coerce_integer(data["priority"], minimum=1, maximum=5)
        if priority is None:
            return None, "Prioridade deve ser entre 1 e 5"
        values["priority"] = priority
    elif not partial:
        values["priority"] = 3

    for field, model in (("user_id", User), ("category_id", Category)):
        if field not in data:
            if not partial:
                values[field] = None
            continue
        raw_id = data[field]
        if raw_id in (None, ""):
            values[field] = None
            continue
        entity_id = _coerce_integer(raw_id, minimum=1)
        if entity_id is None:
            return None, f"{field} inválido"
        if db.session.get(model, entity_id) is None:
            return None, "Usuário não encontrado" if field == "user_id" else "Categoria não encontrada"
        values[field] = entity_id

    if "due_date" in data:
        raw_date = data["due_date"]
        if raw_date in (None, ""):
            values["due_date"] = None
        elif not isinstance(raw_date, str):
            return None, "Formato de data inválido. Use YYYY-MM-DD"
        else:
            try:
                values["due_date"] = datetime.strptime(raw_date, "%Y-%m-%d")
            except ValueError:
                return None, "Formato de data inválido. Use YYYY-MM-DD"
    elif not partial:
        values["due_date"] = None

    if "tags" in data:
        tags = data["tags"]
        if isinstance(tags, list):
            if any(not isinstance(tag, str) for tag in tags):
                return None, "Tags inválidas"
            values["tags"] = ",".join(tags)
        elif tags is None or isinstance(tags, str):
            values["tags"] = tags
        else:
            return None, "Tags inválidas"
    elif not partial:
        values["tags"] = None

    return values, None


def _task_dict(task, *, include_names=False, include_overdue=True):
    result = task.to_dict()
    if include_overdue:
        result["overdue"] = task.is_overdue()
    if include_names:
        result["user_name"] = task.user.name if task.user else None
        result["category_name"] = task.category.name if task.category else None
    return result


def list_tasks(limit, offset, owner_id=None):
    query = Task.query
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    total = query.count()
    tasks = (
        query.options(joinedload(Task.user), joinedload(Task.category))
        .order_by(Task.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_task_dict(task, include_names=True) for task in tasks], total


def get_task(task_id, owner_id=None):
    query = Task.query.filter(Task.id == task_id)
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    task = query.first()
    if task is None:
        return _error("Task não encontrada", 404)
    return _task_dict(task), 200


def create_task(data, owner_id=None):
    if owner_id is not None and isinstance(data, dict):
        data = {**data, "user_id": owner_id}
    values, error = _parse_task_payload(data, partial=False)
    if error:
        return _error(error, 400)
    task = Task(**values)
    try:
        db.session.add(task)
        db.session.commit()
        return task.to_dict(), 201
    except Exception:
        return _commit_error("Erro ao criar task")


def update_task(task_id, data, owner_id=None):
    query = Task.query.filter(Task.id == task_id)
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    task = query.first()
    if task is None:
        return _error("Task não encontrada", 404)
    if owner_id is not None and isinstance(data, dict) and "user_id" in data:
        data = {**data, "user_id": owner_id}
    values, error = _parse_task_payload(data, partial=True)
    if error or not values:
        return _error(error or "Dados inválidos", 400)
    for field, value in values.items():
        setattr(task, field, value)
    task.updated_at = datetime.utcnow()
    try:
        db.session.commit()
        return task.to_dict(), 200
    except Exception:
        return _commit_error("Erro ao atualizar")


def delete_task(task_id, owner_id=None):
    query = Task.query.filter(Task.id == task_id)
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    task = query.first()
    if task is None:
        return _error("Task não encontrada", 404)
    try:
        db.session.delete(task)
        db.session.commit()
        return {"message": "Task deletada com sucesso"}, 200
    except Exception:
        return _commit_error("Erro ao deletar")


def search_tasks(filters, limit, offset, owner_id=None):
    query = Task.query
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    text = filters.get("q", "")
    status = filters.get("status", "")
    if text:
        escaped = text.replace("%", r"\%").replace("_", r"\_")
        query = query.filter(
            or_(Task.title.ilike(f"%{escaped}%"), Task.description.ilike(f"%{escaped}%"))
        )
    if status:
        query = query.filter(Task.status == status)
    if filters.get("priority") is not None:
        query = query.filter(Task.priority == filters["priority"])
    if owner_id is None and filters.get("user_id") is not None:
        query = query.filter(Task.user_id == filters["user_id"])

    total = query.count()
    tasks = query.order_by(Task.id).offset(offset).limit(limit).all()
    return [task.to_dict() for task in tasks], total


def task_stats(owner_id=None):
    query = Task.query
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    grouped = dict(
        query.with_entities(Task.status, func.count(Task.id)).group_by(Task.status).all()
    )
    total = query.count()
    cutoff = datetime.utcnow()
    overdue = query.filter(
        Task.due_date.isnot(None),
        Task.due_date < cutoff,
        Task.status.notin_(["done", "cancelled"]),
    ).count()
    done = grouped.get("done", 0)
    return {
        "total": total,
        "pending": grouped.get("pending", 0),
        "in_progress": grouped.get("in_progress", 0),
        "done": done,
        "cancelled": grouped.get("cancelled", 0),
        "overdue": overdue,
        "completion_rate": round((done / total) * 100, 2) if total else 0,
    }


def list_users(limit, offset):
    total = User.query.count()
    rows = (
        db.session.query(User, func.count(Task.id))
        .outerjoin(Task, Task.user_id == User.id)
        .group_by(User.id)
        .order_by(User.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    result = []
    for user, task_count in rows:
        user_data = user.to_dict()
        user_data["task_count"] = task_count
        result.append(user_data)
    return result, total


def get_user(user_id, limit, offset):
    user = db.session.get(User, user_id)
    if user is None:
        return _error("Usuário não encontrado", 404)
    tasks_query = Task.query.filter_by(user_id=user_id)
    tasks_total = tasks_query.count()
    tasks = tasks_query.order_by(Task.id).offset(offset).limit(limit).all()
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
    if len(password) < 4:
        return _error("Senha deve ter no mínimo 4 caracteres", 400)
    if not isinstance(role, str) or role not in VALID_ROLES:
        return _error("Role inválido", 400)
    if role != "user":
        return _error("Não é permitido atribuir papel privilegiado", 403)
    if User.query.filter_by(email=email).first():
        return _error("Email já cadastrado", 409)

    user = User(name=name.strip(), email=email)
    user.set_password(password)
    user.role = "user"
    try:
        db.session.add(user)
        db.session.commit()
        return user.to_dict(), 201
    except Exception:
        return _commit_error("Erro ao criar usuário")


def update_user(user_id, data):
    user = db.session.get(User, user_id)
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
        existing = User.query.filter_by(email=email).first()
        if existing and existing.id != user_id:
            return _error("Email já cadastrado", 409)
        changes["email"] = email
    if "password" in data:
        password = data["password"]
        if not isinstance(password, str) or len(password) < 4:
            return _error("Senha muito curta", 400)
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
    for field, value in changes.items():
        if field == "password":
            user.set_password(value)
        else:
            setattr(user, field, value)
    try:
        if sensitive_change:
            revoke_user_tokens(user.id)
        db.session.commit()
        return user.to_dict(), 200
    except Exception:
        return _commit_error("Erro ao atualizar")


def delete_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return _error("Usuário não encontrado", 404)
    try:
        AuthToken.query.filter_by(user_id=user_id).delete(synchronize_session=False)
        Task.query.filter_by(user_id=user_id).delete(synchronize_session=False)
        db.session.delete(user)
        db.session.commit()
        return {"message": "Usuário deletado com sucesso"}, 200
    except Exception:
        return _commit_error("Erro ao deletar")


def get_user_tasks(user_id, limit, offset):
    if db.session.get(User, user_id) is None:
        return _error("Usuário não encontrado", 404)
    query = Task.query.filter_by(user_id=user_id)
    total = query.count()
    tasks = query.order_by(Task.id).offset(offset).limit(limit).all()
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
    user = User.query.filter_by(email=email).first()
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


def summary_report(limit, offset):
    cutoff = datetime.utcnow()
    seven_days_ago = cutoff - timedelta(days=7)
    total_tasks = Task.query.count()
    total_users = User.query.count()
    total_categories = Category.query.count()

    status_counts = dict(db.session.query(Task.status, func.count(Task.id)).group_by(Task.status).all())
    priority_counts = dict(db.session.query(Task.priority, func.count(Task.id)).group_by(Task.priority).all())
    overdue_query = Task.query.filter(
        Task.due_date.isnot(None),
        Task.due_date < cutoff,
        Task.status.notin_(["done", "cancelled"]),
    )
    overdue_count = overdue_query.count()
    overdue_tasks = overdue_query.order_by(Task.due_date, Task.id).offset(offset).limit(limit).all()
    overdue_list = [
        {
            "id": task.id,
            "title": task.title,
            "due_date": str(task.due_date),
            "days_overdue": (cutoff - task.due_date).days,
        }
        for task in overdue_tasks
    ]

    user_productivity_total = User.query.count()
    user_rows = (
        db.session.query(
            User.id,
            User.name,
            func.count(Task.id).label("total_tasks"),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0).label("completed_tasks"),
        )
        .outerjoin(Task, Task.user_id == User.id)
        .group_by(User.id, User.name)
        .order_by(User.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    user_stats = []
    for user_id, user_name, user_total, completed in user_rows:
        user_stats.append(
            {
                "user_id": user_id,
                "user_name": user_name,
                "total_tasks": user_total,
                "completed_tasks": completed,
                "completion_rate": round((completed / user_total) * 100, 2) if user_total else 0,
            }
        )

    return {
        "generated_at": str(cutoff),
        "overview": {
            "total_tasks": total_tasks,
            "total_users": total_users,
            "total_categories": total_categories,
        },
        "tasks_by_status": {
            "pending": status_counts.get("pending", 0),
            "in_progress": status_counts.get("in_progress", 0),
            "done": status_counts.get("done", 0),
            "cancelled": status_counts.get("cancelled", 0),
        },
        "tasks_by_priority": {
            "critical": priority_counts.get(1, 0),
            "high": priority_counts.get(2, 0),
            "medium": priority_counts.get(3, 0),
            "low": priority_counts.get(4, 0),
            "minimal": priority_counts.get(5, 0),
        },
        "overdue": {
            "count": overdue_count,
            "tasks": overdue_list,
            "tasks_truncated": offset + len(overdue_list) < overdue_count,
        },
        "recent_activity": {
            "tasks_created_last_7_days": Task.query.filter(Task.created_at >= seven_days_ago).count(),
            "tasks_completed_last_7_days": Task.query.filter(
                Task.status == "done", Task.updated_at >= seven_days_ago
            ).count(),
        },
        "user_productivity": user_stats,
        "user_productivity_total": user_productivity_total,
        "user_productivity_truncated": offset + len(user_stats) < user_productivity_total,
    }


def user_report(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return _error("Usuário não encontrado", 404)
    cutoff = datetime.utcnow()
    overdue_expression = and_(
        Task.due_date.isnot(None),
        Task.due_date < cutoff,
        Task.status.notin_(["done", "cancelled"]),
    )
    row = (
        db.session.query(
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.status == "pending", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.status == "in_progress", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.status == "cancelled", 1), else_=0)), 0),
            func.coalesce(func.sum(case((overdue_expression, 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.priority <= 2, 1), else_=0)), 0),
        )
        .filter(Task.user_id == user_id)
        .one()
    )
    total, done, pending, in_progress, cancelled, overdue, high_priority = row
    return {
        "user": {"id": user.id, "name": user.name, "email": user.email},
        "statistics": {
            "total_tasks": total,
            "done": done,
            "pending": pending,
            "in_progress": in_progress,
            "cancelled": cancelled,
            "overdue": overdue,
            "high_priority": high_priority,
            "completion_rate": round((done / total) * 100, 2) if total else 0,
        },
    }, 200


def list_categories(limit, offset):
    total = Category.query.count()
    rows = (
        db.session.query(Category, func.count(Task.id))
        .outerjoin(Task, Task.category_id == Category.id)
        .group_by(Category.id)
        .order_by(Category.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    result = []
    for category, task_count in rows:
        item = category.to_dict()
        item["task_count"] = task_count
        result.append(item)
    return result, total


def create_category(data):
    if not isinstance(data, dict) or not data:
        return _error("Dados inválidos", 400)
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return _error("Nome é obrigatório", 400)
    if len(name.strip()) > 100:
        return _error("Nome muito longo", 400)
    description = data.get("description", "")
    color = data.get("color", "#000000")
    if description is not None and (not isinstance(description, str) or len(description) > 300):
        return _error("Descrição inválida", 400)
    if color is not None and (not isinstance(color, str) or len(color) > 7):
        return _error("Cor inválida", 400)
    category = Category(
        name=name.strip(),
        description=description,
        color=color,
    )
    try:
        db.session.add(category)
        db.session.commit()
        return category.to_dict(), 201
    except Exception:
        return _commit_error("Erro ao criar categoria")


def update_category(category_id, data):
    category = db.session.get(Category, category_id)
    if category is None:
        return _error("Categoria não encontrada", 404)
    if not isinstance(data, dict):
        return _error("Dados inválidos", 400)
    if not any(field in data for field in ("name", "description", "color")):
        return _error("Dados inválidos", 400)
    for field in ("name", "description", "color"):
        if field not in data:
            continue
        value = data[field]
        if field == "name":
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
                return _error("Nome inválido", 400)
            value = value.strip()
        elif field == "description":
            if value is not None and (not isinstance(value, str) or len(value) > 300):
                return _error("Descrição inválida", 400)
        elif value is not None and (not isinstance(value, str) or len(value) > 7):
            return _error("Cor inválida", 400)
        setattr(category, field, value)
    try:
        db.session.commit()
        return category.to_dict(), 200
    except Exception:
        return _commit_error("Erro ao atualizar")


def delete_category(category_id):
    category = db.session.get(Category, category_id)
    if category is None:
        return _error("Categoria não encontrada", 404)
    try:
        db.session.delete(category)
        db.session.commit()
        return {"message": "Categoria deletada"}, 200
    except Exception:
        return _commit_error("Erro ao deletar")
