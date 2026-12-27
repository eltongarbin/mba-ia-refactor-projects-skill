from sqlalchemy import select, or_, func
from sqlalchemy.orm import joinedload
from database import db
from models import Task


def list_tasks(owner_id=None, filters=None):
    statement = select(Task).options(joinedload(Task.user), joinedload(Task.category)).order_by(Task.id)
    if owner_id is not None: statement = statement.where(Task.user_id == owner_id)
    filters = filters or {}
    if filters.get('q'):
        term = '%' + filters['q'] + '%'
        statement = statement.where(or_(Task.title.like(term), Task.description.like(term)))
    for name in ('status', 'priority', 'user_id'):
        if name in filters: statement = statement.where(getattr(Task, name) == filters[name])
    return list(db.session.scalars(statement).unique())


def get(task_id):
    from validation import positive_id
    positive_id(task_id)
    return db.session.get(Task, task_id)


def grouped(field, owner_id=None):
    statement = select(field, func.count(Task.id)).group_by(field)
    if owner_id is not None: statement = statement.where(Task.user_id == owner_id)
    return dict(db.session.execute(statement).all())
