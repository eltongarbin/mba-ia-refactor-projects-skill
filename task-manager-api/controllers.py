"""Compatibility facade for the existing route-to-use-case imports."""

from services.category_service import (
    create_category,
    delete_category,
    list_categories,
    update_category,
)
from services.report_service import summary_report, user_report
from services.task_service import (
    VALID_STATUSES,
    _parse_task_payload,
    _task_dict,
    create_task,
    delete_task,
    get_task,
    list_tasks,
    search_tasks,
    task_stats,
    update_task,
)
from services.use_case_helpers import (
    MIN_PASSWORD_LENGTH,
    _coerce_integer,
    _commit_error,
    _error,
    _new_password_error,
)
from services.user_service import (
    EMAIL_PATTERN,
    VALID_ROLES,
    create_user,
    delete_user,
    get_user,
    get_user_tasks,
    list_users,
    login,
    logout,
    update_user,
)
