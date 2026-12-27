from sqlalchemy import select, func, case
from database import db
from models import Task, User, Category


def category_counts():
    return db.session.execute(select(Category, func.count(Task.id)).outerjoin(Task).group_by(Category.id).order_by(Category.id)).all()


def user_productivity():
    return db.session.execute(select(User.id, User.name, func.count(Task.id),
        func.coalesce(func.sum(case((Task.status == 'done', 1), else_=0)), 0))
        .outerjoin(Task).group_by(User.id).order_by(User.id)).all()


def get_category(category_id):
    from validation import positive_id
    positive_id(category_id)
    return db.session.get(Category, category_id)
