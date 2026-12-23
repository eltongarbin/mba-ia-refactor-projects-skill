"""HTTP endpoints for report and category use cases."""

from flask import Blueprint, g, jsonify, request

from controllers import (
    create_category as create_category_use_case,
    delete_category as delete_category_use_case,
    list_categories,
    summary_report as summary_report_use_case,
    update_category as update_category_use_case,
    user_report as user_report_use_case,
)
from routes.auth import require_auth, require_roles
from routes.common import collection_response, json_result, pagination_params


report_bp = Blueprint("reports", __name__)


def _page_or_error():
    limit, offset, error, status = pagination_params()
    if error:
        return None, None, (jsonify(error), status)
    return limit, offset, None


@report_bp.route("/reports/summary", methods=["GET"])
@require_roles("admin")
def summary_report():
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response
    return jsonify(summary_report_use_case(limit, offset)), 200


@report_bp.route("/reports/user/<int:user_id>", methods=["GET"])
@require_auth
def user_report(user_id):
    if g.current_user.id != user_id:
        return jsonify({"error": "Acesso não autorizado"}), 403
    return json_result(user_report_use_case(user_id))


@report_bp.route("/categories", methods=["GET"])
@require_roles("admin")
def get_categories():
    limit, offset, error_response = _page_or_error()
    if error_response:
        return error_response
    items, total = list_categories(limit, offset)
    return collection_response(items, total), 200


@report_bp.route("/categories", methods=["POST"])
@require_roles("admin")
def create_category():
    return json_result(create_category_use_case(request.get_json(silent=True)))


@report_bp.route("/categories/<int:cat_id>", methods=["PUT"])
@require_roles("admin")
def update_category(cat_id):
    return json_result(update_category_use_case(cat_id, request.get_json(silent=True)))


@report_bp.route("/categories/<int:cat_id>", methods=["DELETE"])
@require_roles("admin")
def delete_category(cat_id):
    return json_result(delete_category_use_case(cat_id))
