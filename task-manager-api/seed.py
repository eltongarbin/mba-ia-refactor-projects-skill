"""Explicit, idempotent demo seed. Never deletes existing records."""
import os
from app import create_app
from database import db
from models import User, Task, Category
from repositories import users
from validation import text


def seed_data(app):
    with app.app_context():
        password = text(os.environ.get('DEMO_PASSWORD'), 'DEMO_PASSWORD', 12)
        user = users.by_email('demo@example.com')
        if user is None:
            user = User(name='Demo',email='demo@example.com',role='admin')
            user.set_password(password)
            category = Category(name='Backend')
            db.session.add_all([user,category])
            db.session.flush()
            db.session.add(Task(title='Validar aplicação MVC',user_id=user.id,category_id=category.id))
            db.session.commit()
        print('Seed demonstrativo concluído; registros existentes preservados')


if __name__ == '__main__': seed_data(create_app())
