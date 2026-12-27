"""Database queries and writes for task use cases."""

from datetime import datetime

from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from database import db
from models.category import Category
from models.task import Task
from models.user import User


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
    return tasks, total


def get_task(task_id, owner_id=None):
    query = Task.query.filter(Task.id == task_id)
    if owner_id is not None:
        query = query.filter(Task.user_id == owner_id)
    return query.first()


def reference_exists(field, entity_id):
    models = {"user_id": User, "category_id": Category}
    model = models.get(field)
    return model is not None and db.session.get(model, entity_id) is not None


def add_task(task):
    db.session.add(task)


def apply_task_changes(task, values, updated_at):
    for field, value in values.items():
        setattr(task, field, value)
    task.updated_at = updated_at


def delete_task(task):
    db.session.delete(task)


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
    return tasks, total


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
    return grouped, total, overdue
