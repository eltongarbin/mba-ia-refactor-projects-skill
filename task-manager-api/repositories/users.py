from sqlalchemy import select, func
from database import db
from models import User, Task


def by_email(email):
    return db.session.scalar(select(User).where(User.email == email))


def get(user_id):
    from validation import positive_id
    positive_id(user_id)
    return db.session.get(User, user_id)


def with_counts():
    return db.session.execute(select(User, func.count(Task.id)).outerjoin(Task).group_by(User.id).order_by(User.id)).all()
