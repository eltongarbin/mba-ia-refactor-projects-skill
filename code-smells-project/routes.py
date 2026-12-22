"""URL-to-controller mappings for the store API."""

from flask import Blueprint, jsonify

import controllers


api = Blueprint("api", __name__)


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
def criar_produto():
    return controllers.criar_produto()


@api.put("/produtos/<int:id>")
def atualizar_produto(id):
    return controllers.atualizar_produto(id)


@api.delete("/produtos/<int:id>")
def deletar_produto(id):
    return controllers.deletar_produto(id)


@api.get("/usuarios")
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


@api.post("/pedidos")
def criar_pedido():
    return controllers.criar_pedido()


@api.get("/pedidos")
def listar_todos_pedidos():
    return controllers.listar_todos_pedidos()


@api.get("/pedidos/usuario/<int:usuario_id>")
def listar_pedidos_usuario(usuario_id):
    return controllers.listar_pedidos_usuario(usuario_id)


@api.put("/pedidos/<int:pedido_id>/status")
def atualizar_status_pedido(pedido_id):
    return controllers.atualizar_status_pedido(pedido_id)


@api.get("/relatorios/vendas")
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
