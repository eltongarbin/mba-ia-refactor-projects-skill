"""HTTP controllers: validate transport data and map use-case outcomes."""

import math
import sqlite3
from datetime import datetime, timezone

from flask import current_app, g, jsonify, request

import models
import services
from database import get_db


_CATEGORIAS_VALIDAS = (
    "informatica", "moveis", "vestuario", "geral", "eletronicos", "livros"
)
_STATUS_VALIDOS = ("pendente", "aprovado", "enviado", "entregue", "cancelado")


def _json_object():
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else None


def _produto_dados(dados, updating=False):
    if dados is None:
        return None, (jsonify({"erro": "Dados inválidos"}), 400)
    if "nome" not in dados:
        return None, (jsonify({"erro": "Nome é obrigatório"}), 400)
    if "preco" not in dados:
        return None, (jsonify({"erro": "Preço é obrigatório"}), 400)
    if "estoque" not in dados:
        return None, (jsonify({"erro": "Estoque é obrigatório"}), 400)

    nome = dados["nome"]
    descricao = dados.get("descricao", "")
    preco = dados["preco"]
    estoque = dados["estoque"]
    categoria = dados.get("categoria", "geral")

    if not isinstance(nome, str):
        return None, (jsonify({"erro": "Nome inválido"}), 400)
    if not isinstance(descricao, str):
        return None, (jsonify({"erro": "Descrição inválida"}), 400)
    if isinstance(preco, bool) or not isinstance(preco, (int, float)) or not math.isfinite(preco):
        return None, (jsonify({"erro": "Preço inválido"}), 400)
    if isinstance(estoque, bool) or not isinstance(estoque, int):
        return None, (jsonify({"erro": "Estoque inválido"}), 400)
    if preco < 0:
        return None, (jsonify({"erro": "Preço não pode ser negativo"}), 400)
    if estoque < 0:
        return None, (jsonify({"erro": "Estoque não pode ser negativo"}), 400)
    if not updating and len(nome) < 2:
        return None, (jsonify({"erro": "Nome muito curto"}), 400)
    if len(nome) > 200:
        return None, (jsonify({"erro": "Nome muito longo"}), 400)
    if categoria not in _CATEGORIAS_VALIDAS:
        return None, (jsonify({
            "erro": "Categoria inválida. Válidas: " + str(list(_CATEGORIAS_VALIDAS))
        }), 400)

    return (nome, descricao, preco, estoque, categoria), None


def listar_produtos():
    return jsonify({"dados": models.get_todos_produtos(), "sucesso": True}), 200


def buscar_produto(id):
    produto = models.get_produto_por_id(id)
    if produto:
        return jsonify({"dados": produto, "sucesso": True}), 200
    return jsonify({"erro": "Produto não encontrado", "sucesso": False}), 404


def criar_produto():
    dados = _json_object()
    produto, error_response = _produto_dados(dados)
    if error_response:
        return error_response
    product_id = models.criar_produto(*produto)
    return jsonify({
        "dados": {"id": product_id}, "sucesso": True, "mensagem": "Produto criado"
    }), 201


def atualizar_produto(id):
    if not models.get_produto_por_id(id):
        return jsonify({"erro": "Produto não encontrado"}), 404
    dados = _json_object()
    produto, error_response = _produto_dados(dados, updating=True)
    if error_response:
        return error_response
    models.atualizar_produto(id, *produto)
    return jsonify({"sucesso": True, "mensagem": "Produto atualizado"}), 200


def deletar_produto(id):
    if not models.get_produto_por_id(id):
        return jsonify({"erro": "Produto não encontrado"}), 404
    models.deletar_produto(id)
    return jsonify({"sucesso": True, "mensagem": "Produto deletado"}), 200


def buscar_produtos():
    termo = request.args.get("q", "")
    categoria = request.args.get("categoria")
    try:
        preco_min = float(request.args["preco_min"]) if "preco_min" in request.args else None
        preco_max = float(request.args["preco_max"]) if "preco_max" in request.args else None
    except (TypeError, ValueError):
        return jsonify({"erro": "Faixa de preço inválida"}), 400

    if ((preco_min is not None and not math.isfinite(preco_min)) or
            (preco_max is not None and not math.isfinite(preco_max))):
        return jsonify({"erro": "Faixa de preço inválida"}), 400
    if preco_min is not None and preco_max is not None and preco_min > preco_max:
        return jsonify({"erro": "Faixa de preço inválida"}), 400

    resultados = models.buscar_produtos(termo, categoria, preco_min, preco_max)
    return jsonify({"dados": resultados, "total": len(resultados), "sucesso": True}), 200


def listar_usuarios():
    return jsonify({"dados": models.get_todos_usuarios(), "sucesso": True}), 200


def buscar_usuario(id):
    if g.current_user["tipo"] != "admin" and id != g.current_user["id"]:
        return jsonify({"erro": "Usuário não encontrado"}), 404
    usuario = models.get_usuario_por_id(id)
    if usuario:
        return jsonify({"dados": usuario, "sucesso": True}), 200
    return jsonify({"erro": "Usuário não encontrado"}), 404


def criar_usuario():
    dados = _json_object()
    if dados is None:
        return jsonify({"erro": "Dados inválidos"}), 400
    nome = dados.get("nome", "")
    email = dados.get("email", "")
    senha = dados.get("senha", "")
    if not all(isinstance(value, str) and value for value in (nome, email, senha)):
        return jsonify({"erro": "Nome, email e senha são obrigatórios"}), 400

    user_id = models.criar_usuario(nome, email, senha)
    return jsonify({"dados": {"id": user_id}, "sucesso": True}), 201


def login():
    dados = _json_object()
    if dados is None:
        return jsonify({"erro": "Email e senha são obrigatórios"}), 400
    email = dados.get("email", "")
    senha = dados.get("senha", "")
    if not all(isinstance(value, str) and value for value in (email, senha)):
        return jsonify({"erro": "Email e senha são obrigatórios"}), 400

    usuario = models.login_usuario(email, senha)
    if usuario:
        ttl_seconds = current_app.config["AUTH_TOKEN_TTL_SECONDS"]
        access_token, expires_at = models.criar_access_token(usuario["id"], ttl_seconds)
        expires_at_iso = datetime.fromtimestamp(
            expires_at, tz=timezone.utc
        ).isoformat().replace("+00:00", "Z")
        return jsonify({
            "dados": usuario,
            "sucesso": True,
            "mensagem": "Login OK",
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_at": expires_at_iso,
        }), 200
    return jsonify({"erro": "Email ou senha inválidos", "sucesso": False}), 401


def logout():
    models.revogar_access_token(g.auth_token_digest)
    return jsonify({"sucesso": True, "mensagem": "Logout OK"}), 200


def criar_pedido():

    dados = _json_object()
    if dados is None:
        return jsonify({"erro": "Dados inválidos"}), 400
    itens = dados.get("itens", [])
    if not itens:
        return jsonify({"erro": "Pedido deve ter pelo menos 1 item"}), 400
    try:
        resultado = services.criar_pedido(g.current_user["id"], itens)
    except services.OrderValidationError as error:
        return jsonify({"erro": str(error), "sucesso": False}), 400

    return jsonify({
        "dados": resultado,
        "sucesso": True,
        "mensagem": "Pedido criado com sucesso",
    }), 201


def listar_pedidos_usuario(usuario_id):
    if g.current_user["tipo"] != "admin" and usuario_id != g.current_user["id"]:
        return jsonify({"erro": "Usuário não encontrado"}), 404
    return jsonify({"dados": models.get_pedidos_usuario(usuario_id), "sucesso": True}), 200


def listar_todos_pedidos():
    return jsonify({"dados": models.get_todos_pedidos(), "sucesso": True}), 200


def atualizar_status_pedido(pedido_id):
    dados = _json_object()
    if dados is None:
        return jsonify({"erro": "Status inválido"}), 400
    novo_status = dados.get("status", "")
    if novo_status not in _STATUS_VALIDOS:
        return jsonify({"erro": "Status inválido"}), 400
    if not models.atualizar_status_pedido(pedido_id, novo_status):
        return jsonify({"erro": "Pedido não encontrado"}), 404
    return jsonify({"sucesso": True, "mensagem": "Status atualizado"}), 200


def relatorio_vendas():
    return jsonify({"dados": models.relatorio_vendas(), "sucesso": True}), 200


def health_check():
    try:
        get_db().execute("SELECT 1").fetchone()
    except sqlite3.Error:
        current_app.logger.warning("Health check could not reach the database")
        return jsonify({"status": "erro", "detalhes": "Banco de dados indisponível"}), 503
    return jsonify({"status": "ok", "database": "connected", "versao": "1.0.0"}), 200


def index():
    return jsonify({
        "mensagem": "Bem-vindo à API da Loja",
        "versao": "1.0.0",
        "endpoints": {
            "produtos": "/produtos",
            "usuarios": "/usuarios",
            "pedidos": "/pedidos",
            "login": "/login",
            "logout": "/logout",
            "relatorios": "/relatorios/vendas",
            "health": "/health",
        },
    })
