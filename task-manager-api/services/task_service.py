"""Task use cases and their input/response rules."""

from datetime import datetime

from database import db
from models.task import Task
from repositories import task_repository
from services.use_case_helpers import _commit_error, _coerce_integer, _error


VALID_STATUSES = {"pending", "in_progress", "done", "cancelled"}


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

    for field in ("user_id", "category_id"):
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
        if not task_repository.reference_exists(field, entity_id):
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
    tasks, total = task_repository.list_tasks(limit, offset, owner_id)
    return [_task_dict(task, include_names=True) for task in tasks], total


def get_task(task_id, owner_id=None):
    task = task_repository.get_task(task_id, owner_id)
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
        task_repository.add_task(task)
        db.session.commit()
        return task.to_dict(), 201
    except Exception:
        return _commit_error("Erro ao criar task")


def update_task(task_id, data, owner_id=None):
    task = task_repository.get_task(task_id, owner_id)
    if task is None:
        return _error("Task não encontrada", 404)
    if owner_id is not None and isinstance(data, dict) and "user_id" in data:
        data = {**data, "user_id": owner_id}
    values, error = _parse_task_payload(data, partial=True)
    if error or not values:
        return _error(error or "Dados inválidos", 400)
    task_repository.apply_task_changes(task, values, datetime.utcnow())
    try:
        db.session.commit()
        return task.to_dict(), 200
    except Exception:
        return _commit_error("Erro ao atualizar")


def delete_task(task_id, owner_id=None):
    task = task_repository.get_task(task_id, owner_id)
    if task is None:
        return _error("Task não encontrada", 404)
    try:
        task_repository.delete_task(task)
        db.session.commit()
        return {"message": "Task deletada com sucesso"}, 200
    except Exception:
        return _commit_error("Erro ao deletar")


def search_tasks(filters, limit, offset, owner_id=None):
    tasks, total = task_repository.search_tasks(filters, limit, offset, owner_id)
    return [task.to_dict() for task in tasks], total


def task_stats(owner_id=None):
    grouped, total, overdue = task_repository.task_stats(owner_id)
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
