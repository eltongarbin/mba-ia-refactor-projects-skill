"""HTTP endpoints for user and login use cases."""

from flask import Blueprint, jsonify, request

from controllers import (
    create_user as create_user_use_case,
    delete_user as delete_user_use_case,
    get_user as get_user_use_case,
    get_user_tasks as get_user_tasks_use_case,
    list_users,
    login as login_use_case,
    update_user as update_user_use_case,
)
from routes.common import collection_response, json_result, pagination_params


user_bp = Blueprint("users", __name__)


def _page_or_error():
    limit, offset, error, status = pagination_params()
    if error:
        return None, None, (jsonify(error), status)
    return limit, offset, None


@user_bp.route("/users", methods=["GET"])
def get_users():
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response
    items, total = list_users(limit, offset)
    return collection_response(items, total), 200


@user_bp.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response
    return json_result(get_user_use_case(user_id, limit, offset))


@user_bp.route("/users", methods=["POST"])
def create_user():
    return json_result(create_user_use_case(request.get_json(silent=True)))


@user_bp.route("/users/<int:user_id>", methods=["PUT"])
def update_user(user_id):
    return json_result(update_user_use_case(user_id, request.get_json(silent=True)))


@user_bp.route("/users/<int:user_id>", methods=["DELETE"])
def delete_user(user_id):
    # Kept for URL/method compatibility; not exercised by the safe smoke suite.
    return json_result(delete_user_use_case(user_id))


@user_bp.route("/users/<int:user_id>/tasks", methods=["GET"])
def get_user_tasks(user_id):
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response
    result = get_user_tasks_use_case(user_id, limit, offset)
    if len(result) == 2:
        return json_result(result)
    items, total, status = result
    return collection_response(items, total), status


@user_bp.route("/login", methods=["POST"])
def login():
    return json_result(login_use_case(request.get_json(silent=True)))
