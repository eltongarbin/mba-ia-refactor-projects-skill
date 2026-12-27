"""Database queries and writes for category use cases."""

from sqlalchemy import func

from database import db
from models.category import Category
from models.task import Task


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
    return rows, total


def get_category(category_id):
    return db.session.get(Category, category_id)


def add_category(category):
    db.session.add(category)


def apply_category_changes(category, changes):
    for field, value in changes.items():
        setattr(category, field, value)


def delete_category(category):
    db.session.delete(category)
