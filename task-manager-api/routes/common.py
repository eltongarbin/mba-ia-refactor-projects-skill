"""Shared HTTP parsing and response helpers for route modules."""

from flask import current_app, jsonify, request


def pagination_params():
    try:
        default_limit = int(current_app.config.get("DEFAULT_PAGE_SIZE", 50))
        max_limit = int(current_app.config.get("MAX_PAGE_SIZE", 100))
        limit = int(request.args.get("limit", default_limit))
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError, OverflowError):
        return None, None, {"error": "Parâmetros de paginação inválidos"}, 400
    if max_limit < 1 or limit < 1 or limit > max_limit or offset < 0:
        return None, None, {"error": "Parâmetros de paginação inválidos"}, 400
    return limit, offset, None, None


def integer_query_param(name, *, minimum=None, maximum=None):
    raw_value = request.args.get(name)
    if raw_value is None:
        return None, None
    try:
        value = int(raw_value)
    except (TypeError, ValueError, OverflowError):
        return None, {"error": f"Parâmetro {name} inválido"}
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        return None, {"error": f"Parâmetro {name} inválido"}
    return value, None


def collection_response(items, total):
    response = jsonify(items)
    response.headers["X-Total-Count"] = str(total)
    return response


def json_result(result):
    payload, status = result
    return jsonify(payload), status
