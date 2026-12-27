from datetime import timedelta
from database import db
from models import Task, Category
from repositories import tasks, reports
from services import user_service
from validation import category_data
from auth import require_privileged
from errors import DomainError
from utils.helpers import utc_now, calculate_percentage, VALID_STATUSES


def summary(actor):
    require_privileged(actor)
    now = utc_now()
    task_rows = tasks.list_tasks()
    status = tasks.grouped(Task.status)
    priorities = tasks.grouped(Task.priority)
    productivity = reports.user_productivity()
    category_rows = reports.category_counts()
    overdue = [task for task in task_rows if task.is_overdue()]
    recent = now - timedelta(days=7)
    return {'generated_at': str(now),
            'overview': {'total_tasks': len(task_rows), 'total_users': len(productivity), 'total_categories': len(category_rows)},
            'tasks_by_status': {key: status.get(key, 0) for key in VALID_STATUSES},
            'tasks_by_priority': {label: priorities.get(index, 0) for index, label in enumerate(('critical','high','medium','low','minimal'),1)},
            'overdue': {'count': len(overdue), 'tasks': [{'id': task.id, 'title': task.title, 'due_date': str(task.due_date), 'days_overdue': (now-task.due_date).days} for task in overdue]},
            'recent_activity': {'tasks_created_last_7_days': sum(task.created_at >= recent for task in task_rows),
                                'tasks_completed_last_7_days': sum(task.status == 'done' and task.updated_at >= recent for task in task_rows)},
            'user_productivity': [{'user_id': uid, 'user_name': name, 'total_tasks': total, 'completed_tasks': done,
                                  'completion_rate': calculate_percentage(done,total)} for uid,name,total,done in productivity]}


def user_report(user_id, actor):
    user = user_service.get(user_id, actor)
    records = tasks.list_tasks(user_id)
    counts = {status: sum(task.status == status for task in records) for status in VALID_STATUSES}
    return {'user': {'id': user.id, 'name': user.name, 'email': user.email},
            'statistics': {'total_tasks': len(records), **counts, 'overdue': sum(task.is_overdue() for task in records),
                           'high_priority': sum(task.priority <= 2 for task in records),
                           'completion_rate': calculate_percentage(counts['done'],len(records))}}


def get_category(category_id):
    category = reports.get_category(category_id)
    if category is None: raise DomainError('Categoria não encontrada',404)
    return category


def save_category(data, actor, category_id=None):
    require_privileged(actor)
    values = category_data(data, creating=category_id is None)
    category = get_category(category_id) if category_id is not None else Category()
    for key,value in values.items(): setattr(category,key,value)
    db.session.add(category)
    db.session.commit()
    return category


def delete_category(category_id, actor):
    require_privileged(actor)
    category = get_category(category_id)
    db.session.execute(db.update(Task).where(Task.category_id == category_id).values(category_id=None))
    db.session.delete(category)
    db.session.commit()
