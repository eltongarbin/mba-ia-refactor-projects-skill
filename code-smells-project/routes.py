"""URL-to-controller mappings and request authorization for the store API."""

from functools import wraps

from flask import Blueprint, g, jsonify, request

import controllers
import models


api = Blueprint("api", __name__)


_PUBLIC_ENDPOINTS = {
    ("api.health_check", "GET"),
    ("api.criar_usuario", "POST"),
    ("api.login", "POST"),
}


def _unauthorized():
    response = jsonify({"erro": "Autenticação necessária", "sucesso": False})
    response.status_code = 401
    response.headers["WWW-Authenticate"] = "Bearer"
    return response


@api.before_request
def authenticate_request():
    if (request.endpoint, request.method) in _PUBLIC_ENDPOINTS:
        return None

    authorization = request.headers.get("Authorization", "")
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or len(parts[1]) > 512:
        return _unauthorized()

    token_record = models.get_active_access_token(parts[1])
    if token_record is None:
        return _unauthorized()

    g.current_user = {
        key: token_record[key] for key in ("id", "nome", "email", "tipo")
    }
    g.auth_token_digest = token_record["token_digest"]
    return None


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.current_user["tipo"] != "admin":
            return jsonify({"erro": "Acesso restrito a administradores", "sucesso": False}), 403
        return view(*args, **kwargs)
    return wrapped


@api.get("/")
def index():
    return controllers.index()


@api.get("/produtos")
def listar_produtos():
    return controllers.listar_produtos()


@api.get("/produtos/busca")
def buscar_produtos():
    return controllers.buscar_produtos()


@api.get("/produtos/<int:id>")
def buscar_produto(id):
    return controllers.buscar_produto(id)


@api.post("/produtos")
@admin_required
def criar_produto():
    return controllers.criar_produto()


@api.put("/produtos/<int:id>")
@admin_required
def atualizar_produto(id):
    return controllers.atualizar_produto(id)


@api.delete("/produtos/<int:id>")
@admin_required
def deletar_produto(id):
    return controllers.deletar_produto(id)


@api.get("/usuarios")
@admin_required
def listar_usuarios():
    return controllers.listar_usuarios()


@api.get("/usuarios/<int:id>")
def buscar_usuario(id):
    return controllers.buscar_usuario(id)


@api.post("/usuarios")
def criar_usuario():
    return controllers.criar_usuario()


@api.post("/login")
def login():
    return controllers.login()


@api.post("/logout")
def logout():
    return controllers.logout()


@api.post("/pedidos")
def criar_pedido():
    return controllers.criar_pedido()


@api.get("/pedidos")
@admin_required
def listar_todos_pedidos():
    return controllers.listar_todos_pedidos()


@api.get("/pedidos/usuario/<int:usuario_id>")
def listar_pedidos_usuario(usuario_id):
    return controllers.listar_pedidos_usuario(usuario_id)


@api.put("/pedidos/<int:pedido_id>/status")
@admin_required
def atualizar_status_pedido(pedido_id):
    return controllers.atualizar_status_pedido(pedido_id)


@api.get("/relatorios/vendas")
@admin_required
def relatorio_vendas():
    return controllers.relatorio_vendas()


@api.get("/health")
def health_check():
    return controllers.health_check()


def _admin_endpoint_desativado():
    # Deliberately do not inspect the request body or touch the database here.
    return jsonify({"erro": "Endpoint administrativo desativado", "sucesso": False}), 410


@api.post("/admin/reset-db")
def reset_database():
    return _admin_endpoint_desativado()


@api.post("/admin/query")
def executar_query():
    return _admin_endpoint_desativado()
