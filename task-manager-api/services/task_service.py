from database import db
from models import Task
from errors import DomainError
from validation import task_data, positive_id
from utils.helpers import VALID_STATUSES, utc_now, calculate_percentage
from repositories import tasks, users, reports
from auth import privileged, require_owner


def scope(actor): return None if privileged(actor) else actor.id


def get(task_id, actor):
    task = tasks.get(task_id)
    if task is None: raise DomainError('Task não encontrada', 404)
    require_owner(actor, task.user_id)
    return task


def listing(actor, args=None):
    filters = dict(args or {})
    if 'status' in filters and filters['status'] not in VALID_STATUSES: raise DomainError('Status inválido')
    for name in ('priority', 'user_id'):
        if name in filters:
            try: filters[name] = positive_id(int(filters[name]))
            except (ValueError, TypeError): raise DomainError('Filtro inválido') from None
    if 'priority' in filters and filters['priority'] > 5: raise DomainError('Prioridade inválida')
    return tasks.list_tasks(scope(actor), filters)


def save(data, actor, task_id=None):
    values = task_data(data, creating=task_id is None)
    task = get(task_id, actor) if task_id is not None else Task(user_id=actor.id)
    if 'user_id' in values:
        require_owner(actor, values['user_id'])
        if values['user_id'] is not None and users.get(values['user_id']) is None: raise DomainError('Usuário não encontrado', 404)
    if values.get('category_id') is not None and reports.get_category(values['category_id']) is None:
        raise DomainError('Categoria não encontrada', 404)
    for key, value in values.items(): setattr(task, key, value)
    task.updated_at = utc_now()
    db.session.add(task)
    db.session.commit()
    return task


def delete(task_id, actor):
    db.session.delete(get(task_id, actor))
    db.session.commit()


def stats(actor):
    counts = tasks.grouped(Task.status, scope(actor))
    all_tasks = tasks.list_tasks(scope(actor))
    total = sum(counts.values())
    return {'total': total, **{status: counts.get(status, 0) for status in VALID_STATUSES},
            'overdue': sum(task.is_overdue() for task in all_tasks),
            'completion_rate': calculate_percentage(counts.get('done', 0), total)}
