"""HTTP endpoints for task use cases."""

from flask import Blueprint, jsonify, request

from controllers import (
    create_task as create_task_use_case,
    delete_task as delete_task_use_case,
    get_task as get_task_use_case,
    list_tasks,
    search_tasks as search_tasks_use_case,
    task_stats as task_stats_use_case,
    update_task as update_task_use_case,
)
from routes.common import collection_response, integer_query_param, json_result, pagination_params


task_bp = Blueprint("tasks", __name__)


def _page_or_error():
    limit, offset, error, status = pagination_params()
    if error:
        return None, None, (jsonify(error), status)
    return limit, offset, None


@task_bp.route("/tasks", methods=["GET"])
def get_tasks():
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response
    items, total = list_tasks(limit, offset)
    return collection_response(items, total), 200


@task_bp.route("/tasks/<int:task_id>", methods=["GET"])
def get_task(task_id):
    return json_result(get_task_use_case(task_id))


@task_bp.route("/tasks", methods=["POST"])
def create_task():
    return json_result(create_task_use_case(request.get_json(silent=True)))


@task_bp.route("/tasks/<int:task_id>", methods=["PUT"])
def update_task(task_id):
    return json_result(update_task_use_case(task_id, request.get_json(silent=True)))


@task_bp.route("/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    # Kept for URL/method compatibility; not exercised by the safe smoke suite.
    return json_result(delete_task_use_case(task_id))


@task_bp.route("/tasks/search", methods=["GET"])
def search_tasks():
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response

    priority = None
    if request.args.get("priority") not in (None, ""):
        priority, error = integer_query_param("priority", minimum=1, maximum=5)
        if error:
            return jsonify(error), 400

    user_id = None
    if request.args.get("user_id") not in (None, ""):
        user_id, error = integer_query_param("user_id", minimum=1)
        if error:
            return jsonify(error), 400

    filters = {
        "q": request.args.get("q", ""),
        "status": request.args.get("status", ""),
        "priority": priority,
        "user_id": user_id,
    }
    items, total = search_tasks_use_case(filters, limit, offset)
    return collection_response(items, total), 200


@task_bp.route("/tasks/stats", methods=["GET"])
def task_stats():
    return jsonify(task_stats_use_case()), 200
