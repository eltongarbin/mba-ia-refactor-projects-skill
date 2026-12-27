"""Aggregate database queries for report use cases."""

from sqlalchemy import and_, case, func

from database import db
from models.category import Category
from models.task import Task
from models.user import User


def get_summary_data(cutoff, seven_days_ago, limit, offset):
    total_tasks = Task.query.count()
    total_users = User.query.count()
    total_categories = Category.query.count()

    status_counts = dict(
        db.session.query(Task.status, func.count(Task.id)).group_by(Task.status).all()
    )
    priority_counts = dict(
        db.session.query(Task.priority, func.count(Task.id)).group_by(Task.priority).all()
    )
    overdue_query = Task.query.filter(
        Task.due_date.isnot(None),
        Task.due_date < cutoff,
        Task.status.notin_(["done", "cancelled"]),
    )
    overdue_count = overdue_query.count()
    overdue_tasks = (
        overdue_query.order_by(Task.due_date, Task.id).offset(offset).limit(limit).all()
    )

    user_productivity_total = User.query.count()
    user_productivity_rows = (
        db.session.query(
            User.id,
            User.name,
            func.count(Task.id).label("total_tasks"),
            func.coalesce(
                func.sum(case((Task.status == "done", 1), else_=0)), 0
            ).label("completed_tasks"),
        )
        .outerjoin(Task, Task.user_id == User.id)
        .group_by(User.id, User.name)
        .order_by(User.id)
        .offset(offset)
        .limit(limit)
        .all()
    )

    created_last_seven_days = Task.query.filter(Task.created_at >= seven_days_ago).count()
    completed_last_seven_days = Task.query.filter(
        Task.status == "done", Task.updated_at >= seven_days_ago
    ).count()

    return {
        "total_tasks": total_tasks,
        "total_users": total_users,
        "total_categories": total_categories,
        "status_counts": status_counts,
        "priority_counts": priority_counts,
        "overdue_count": overdue_count,
        "overdue_tasks": overdue_tasks,
        "user_productivity_total": user_productivity_total,
        "user_productivity_rows": user_productivity_rows,
        "tasks_created_last_7_days": created_last_seven_days,
        "tasks_completed_last_7_days": completed_last_seven_days,
    }


def get_user_report_data(user_id, cutoff):
    user = db.session.get(User, user_id)
    if user is None:
        return None, None

    overdue_expression = and_(
        Task.due_date.isnot(None),
        Task.due_date < cutoff,
        Task.status.notin_(["done", "cancelled"]),
    )
    row = (
        db.session.query(
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.status == "pending", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.status == "in_progress", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.status == "cancelled", 1), else_=0)), 0),
            func.coalesce(func.sum(case((overdue_expression, 1), else_=0)), 0),
            func.coalesce(func.sum(case((Task.priority <= 2, 1), else_=0)), 0),
        )
        .filter(Task.user_id == user_id)
        .one()
    )
    return user, row
