"""Report use cases and response assembly."""

from datetime import datetime, timedelta

from repositories import report_repository
from services.use_case_helpers import _error


def summary_report(limit, offset):
    cutoff = datetime.utcnow()
    seven_days_ago = cutoff - timedelta(days=7)
    data = report_repository.get_summary_data(cutoff, seven_days_ago, limit, offset)

    overdue_list = [
        {
            "id": task.id,
            "title": task.title,
            "due_date": str(task.due_date),
            "days_overdue": (cutoff - task.due_date).days,
        }
        for task in data["overdue_tasks"]
    ]

    user_stats = []
    for user_id, user_name, user_total, completed in data["user_productivity_rows"]:
        user_stats.append(
            {
                "user_id": user_id,
                "user_name": user_name,
                "total_tasks": user_total,
                "completed_tasks": completed,
                "completion_rate": round((completed / user_total) * 100, 2) if user_total else 0,
            }
        )

    status_counts = data["status_counts"]
    priority_counts = data["priority_counts"]
    overdue_count = data["overdue_count"]
    user_productivity_total = data["user_productivity_total"]
    return {
        "generated_at": str(cutoff),
        "overview": {
            "total_tasks": data["total_tasks"],
            "total_users": data["total_users"],
            "total_categories": data["total_categories"],
        },
        "tasks_by_status": {
            "pending": status_counts.get("pending", 0),
            "in_progress": status_counts.get("in_progress", 0),
            "done": status_counts.get("done", 0),
            "cancelled": status_counts.get("cancelled", 0),
        },
        "tasks_by_priority": {
            "critical": priority_counts.get(1, 0),
            "high": priority_counts.get(2, 0),
            "medium": priority_counts.get(3, 0),
            "low": priority_counts.get(4, 0),
            "minimal": priority_counts.get(5, 0),
        },
        "overdue": {
            "count": overdue_count,
            "tasks": overdue_list,
            "tasks_truncated": offset + len(overdue_list) < overdue_count,
        },
        "recent_activity": {
            "tasks_created_last_7_days": data["tasks_created_last_7_days"],
            "tasks_completed_last_7_days": data["tasks_completed_last_7_days"],
        },
        "user_productivity": user_stats,
        "user_productivity_total": user_productivity_total,
        "user_productivity_truncated": offset + len(user_stats) < user_productivity_total,
    }


def user_report(user_id):
    cutoff = datetime.utcnow()
    user, row = report_repository.get_user_report_data(user_id, cutoff)
    if user is None:
        return _error("Usuário não encontrado", 404)
    total, done, pending, in_progress, cancelled, overdue, high_priority = row
    return {
        "user": {"id": user.id, "name": user.name, "email": user.email},
        "statistics": {
            "total_tasks": total,
            "done": done,
            "pending": pending,
            "in_progress": in_progress,
            "cancelled": cancelled,
            "overdue": overdue,
            "high_priority": high_priority,
            "completion_rate": round((done / total) * 100, 2) if total else 0,
        },
    }, 200
