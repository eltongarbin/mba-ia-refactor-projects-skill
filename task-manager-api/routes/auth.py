"""Authentication and role decorators shared by HTTP routes."""

from functools import wraps

from flask import g, jsonify, request

from services.auth_service import find_valid_token


def _authenticate_request():
    authorization = request.headers.get("Authorization", "")
    scheme, separator, raw_token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not raw_token or raw_token.strip() != raw_token:
        return jsonify({"error": "Token bearer ausente ou inválido"}), 401

    user, token = find_valid_token(raw_token)
    if user is None:
        return jsonify({"error": "Token inválido, expirado ou revogado"}), 401
    if not user.active:
        return jsonify({"error": "Credenciais inválidas"}), 401

    g.current_user = user
    g.auth_token = token
    return None


def require_auth(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        error_response = _authenticate_request()
        if error_response is not None:
            return error_response
        return view(*args, **kwargs)

    return wrapped


def require_roles(*roles):
    """Authenticate on every request, then require the account's live role."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            error_response = _authenticate_request()
            if error_response is not None:
                return error_response
            if g.current_user.role not in roles:
                return jsonify({"error": "Acesso não autorizado"}), 403
            return view(*args, **kwargs)

        return wrapped

    return decorator
