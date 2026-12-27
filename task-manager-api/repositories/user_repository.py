"""Database queries and writes for user use cases."""

from sqlalchemy import func

from database import db
from models.auth_token import AuthToken
from models.task import Task
from models.user import User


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
    return rows, total


def get_user(user_id):
    return db.session.get(User, user_id)


def get_user_tasks(user_id, limit, offset):
    query = Task.query.filter_by(user_id=user_id)
    total = query.count()
    tasks = query.order_by(Task.id).offset(offset).limit(limit).all()
    return tasks, total


def find_by_email(email):
    return User.query.filter_by(email=email).first()


def add_user(user):
    db.session.add(user)


def apply_user_changes(user, changes):
    for field, value in changes.items():
        if field == "password":
            user.set_password(value)
        else:
            setattr(user, field, value)


def delete_user_and_owned_data(user_id, user):
    AuthToken.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    Task.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    db.session.delete(user)
