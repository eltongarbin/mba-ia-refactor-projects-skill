"""HTTP controllers: validate transport data and map use-case outcomes."""

import sqlite3
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

from flask import current_app, g, jsonify, request

import models
import services
from database import get_db


_CATEGORIAS_VALIDAS = (
    "informatica", "moveis", "vestuario", "geral", "eletronicos", "livros"
)
_STATUS_VALIDOS = ("pendente", "aprovado", "enviado", "entregue", "cancelado")
_SQLITE_MAX_INTEGER = 2**63 - 1
_DEFAULT_PER_PAGE = 100
_MAX_PER_PAGE = 100


def _preco_em_centavos(value, allow_string=False):
    valid_types = (int, float, str, Decimal) if allow_string else (int, float, Decimal)
    if isinstance(value, bool) or not isinstance(value, valid_types):
        return None, "Preço inválido"
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None, "Preço inválido"
    if not amount.is_finite():
        return None, "Preço inválido"
    if amount < 0:
        return None, "Preço não pode ser negativo"
    if amount > Decimal(_SQLITE_MAX_INTEGER) / 100:
        return None, "Preço inválido"

    cents = amount * 100
    if cents != cents.to_integral_value():
        return None, "Preço deve ter no máximo duas casas decimais"
    return int(cents), None


def _parametro_paginacao(nome, padrao, maximo=None):
    values = request.args.getlist(nome)
    if not values:
        return padrao
    if len(values) != 1 or not values[0].isascii() or not values[0].isdecimal():
        return None
    try:
        value = int(values[0])
    except ValueError:
        return None
    if value < 1 or (maximo is not None and value > maximo):
        return None
    return value


def _paginacao_pedidos():
    page = _parametro_paginacao("page", 1)
    per_page = _parametro_paginacao("per_page", _DEFAULT_PER_PAGE, _MAX_PER_PAGE)
    if page is None or per_page is None:
        return None, None, (jsonify({
            "erro": "Parâmetros de paginação inválidos", "sucesso": False
        }), 400), None
    offset = (page - 1) * per_page
    if offset > _SQLITE_MAX_INTEGER:
        return None, None, (jsonify({
            "erro": "Parâmetros de paginação inválidos", "sucesso": False
        }), 400), None
    return page, per_page, None, offset


def _paginacao_metadata(page, per_page, total):
    return {
        "pagina": page,
        "por_pagina": per_page,
        "total": total,
        "total_paginas": (total + per_page - 1) // per_page,
    }


def _json_object():
    if not request.is_json:
        return None
    try:
        payload = current_app.json.loads(
            request.get_data(cache=True), parse_float=Decimal
        )
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _produto_dados(dados):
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
    preco_centavos, price_error = _preco_em_centavos(preco)
    if price_error:
        return None, (jsonify({"erro": price_error}), 400)
    if isinstance(estoque, bool) or not isinstance(estoque, int):
        return None, (jsonify({"erro": "Estoque inválido"}), 400)
    if estoque < 0:
        return None, (jsonify({"erro": "Estoque não pode ser negativo"}), 400)
    if len(nome) < 2:
        return None, (jsonify({"erro": "Nome muito curto"}), 400)
    if len(nome) > 200:
        return None, (jsonify({"erro": "Nome muito longo"}), 400)
    if categoria not in _CATEGORIAS_VALIDAS:
        return None, (jsonify({
            "erro": "Categoria inválida. Válidas: " + str(list(_CATEGORIAS_VALIDAS))
        }), 400)

    return (nome, descricao, preco_centavos, estoque, categoria), None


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
    produto, error_response = _produto_dados(dados)
    if error_response:
        return error_response
    if not models.atualizar_produto(id, *produto):
        return jsonify({"erro": "Produto não encontrado"}), 404
    return jsonify({"sucesso": True, "mensagem": "Produto atualizado"}), 200


def deletar_produto(id):
    if not models.get_produto_por_id(id):
        return jsonify({"erro": "Produto não encontrado"}), 404
    if not models.deletar_produto(id):
        return jsonify({"erro": "Produto não encontrado"}), 404
    return jsonify({"sucesso": True, "mensagem": "Produto deletado"}), 200


def buscar_produtos():
    termo = request.args.get("q", "")
    categoria = request.args.get("categoria")
    preco_min_centavos = None
    preco_max_centavos = None
    if "preco_min" in request.args:
        preco_min_centavos, price_error = _preco_em_centavos(
            request.args["preco_min"], allow_string=True
        )
        if price_error:
            return jsonify({"erro": "Faixa de preço inválida"}), 400
    if "preco_max" in request.args:
        preco_max_centavos, price_error = _preco_em_centavos(
            request.args["preco_max"], allow_string=True
        )
        if price_error:
            return jsonify({"erro": "Faixa de preço inválida"}), 400

    if (preco_min_centavos is not None and preco_max_centavos is not None and
            preco_min_centavos > preco_max_centavos):
        return jsonify({"erro": "Faixa de preço inválida"}), 400

    resultados = models.buscar_produtos(
        termo, categoria, preco_min_centavos, preco_max_centavos
    )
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
    try:
        user_id = models.criar_usuario(nome, email, senha)
    except models.DuplicateEmailError:
        return jsonify({
            "erro": "Email já cadastrado", "sucesso": False
        }), 409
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
    page, per_page, error_response, offset = _paginacao_pedidos()
    if error_response:
        return error_response
    pedidos = models.get_pedidos_usuario(usuario_id, per_page, offset)
    total = models.count_pedidos_usuario(usuario_id)
    return jsonify({
        "dados": pedidos,
        "sucesso": True,
        "paginacao": _paginacao_metadata(page, per_page, total),
    }), 200


def listar_todos_pedidos():
    page, per_page, error_response, offset = _paginacao_pedidos()
    if error_response:
        return error_response
    pedidos = models.get_todos_pedidos(per_page, offset)
    total = models.count_todos_pedidos()
    return jsonify({
        "dados": pedidos,
        "sucesso": True,
        "paginacao": _paginacao_metadata(page, per_page, total),
    }), 200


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
