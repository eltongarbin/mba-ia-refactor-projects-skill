"""SQLite persistence functions for the store API."""

import hashlib
import secrets
import sqlite3
import time

from database import get_db
from werkzeug.security import check_password_hash, generate_password_hash


_PRODUCT_COLUMNS = (
    "id, nome, descricao, preco_centavos, estoque, categoria, ativo, criado_em"
)


class DuplicateEmailError(ValueError):
    """Raised when an email already belongs to another user."""


def _major_units(cents):
    return cents / 100


def _product_dict(row):
    if row is None:
        return None
    product = {key: row[key] for key in (
        "id", "nome", "descricao", "estoque", "categoria", "ativo", "criado_em"
    )}
    product["preco"] = _major_units(row["preco_centavos"])
    return product


def _product_order_dict(row):
    product = _product_dict(row)
    if product is not None:
        product["preco_centavos"] = row["preco_centavos"]
    return product


def _user_public_dict(row):
    if row is None:
        return None
    return {key: row[key] for key in ("id", "nome", "email", "tipo", "criado_em")}


def get_todos_produtos(limit=100):
    rows = get_db().execute(
        f"SELECT {_PRODUCT_COLUMNS} FROM produtos ORDER BY id LIMIT ?", (limit,)
    ).fetchall()
    return [_product_dict(row) for row in rows]


def get_produto_por_id(product_id):
    row = get_db().execute(
        f"SELECT {_PRODUCT_COLUMNS} FROM produtos WHERE id = ?", (product_id,)
    ).fetchone()
    return _product_dict(row)


def get_produto_para_pedido(product_id):
    row = get_db().execute(
        f"SELECT {_PRODUCT_COLUMNS} FROM produtos WHERE id = ?", (product_id,)
    ).fetchone()
    return _product_order_dict(row)


def criar_produto(nome, descricao, preco_centavos, estoque, categoria):
    preco = _major_units(preco_centavos)
    cursor = get_db().execute(
        "INSERT INTO produtos (nome, descricao, preco, preco_centavos, estoque, categoria) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (nome, descricao, preco, preco_centavos, estoque, categoria),
    )
    get_db().commit()
    return cursor.lastrowid


def atualizar_produto(product_id, nome, descricao, preco_centavos, estoque, categoria):
    cursor = get_db().execute(
        "UPDATE produtos SET nome = ?, descricao = ?, preco = ?, preco_centavos = ?, "
        "estoque = ?, categoria = ? WHERE id = ?",
        (nome, descricao, _major_units(preco_centavos), preco_centavos,
         estoque, categoria, product_id),
    )
    get_db().commit()
    return cursor.rowcount > 0


def deletar_produto(product_id):
    cursor = get_db().execute("DELETE FROM produtos WHERE id = ?", (product_id,))
    get_db().commit()
    return cursor.rowcount > 0


def get_todos_usuarios(limit=100):
    rows = get_db().execute(
        "SELECT id, nome, email, tipo, criado_em FROM usuarios ORDER BY id LIMIT ?",
        (limit,),
    ).fetchall()
    return [_user_public_dict(row) for row in rows]


def get_usuario_por_id(user_id):
    row = get_db().execute(
        "SELECT id, nome, email, tipo, criado_em FROM usuarios WHERE id = ?", (user_id,)
    ).fetchone()
    return _user_public_dict(row)


def usuario_existe(user_id):
    return get_db().execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (user_id,)
    ).fetchone() is not None


def login_usuario(email, senha):
    db = get_db()
    row = db.execute(
        "SELECT id, nome, email, tipo, senha, ativo FROM usuarios WHERE email = ?",
        (email,),
    ).fetchone()
    if row is None:
        return None

    try:
        password_matches = check_password_hash(row["senha"], senha)
    except (TypeError, ValueError):
        # Plaintext and malformed legacy values require the explicit migration;
        # never fall back to comparing a submitted password with stored text.
        password_matches = False

    if not password_matches or row["ativo"] != 1:
        return None
    return {key: row[key] for key in ("id", "nome", "email", "tipo")}


def criar_usuario(nome, email, senha):
    try:
        cursor = get_db().execute(
            "INSERT INTO usuarios (nome, email, senha, tipo) "
            "VALUES (?, ?, ?, 'cliente')",
            (nome, email, generate_password_hash(senha)),
        )
    except sqlite3.IntegrityError as error:
        if "UNIQUE constraint failed: usuarios.email" in str(error):
            raise DuplicateEmailError("Email já cadastrado") from error
        raise
    get_db().commit()
    return cursor.lastrowid


def criar_access_token(usuario_id, ttl_seconds):
    if type(ttl_seconds) is not int or ttl_seconds <= 0:
        raise ValueError("Token lifetime must be a positive integer")

    token = secrets.token_urlsafe(32)
    token_digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    expires_at = now + ttl_seconds
    get_db().execute(
        "INSERT INTO auth_tokens (token_digest, usuario_id, expires_at, criado_em) "
        "VALUES (?, ?, ?, ?)",
        (token_digest, usuario_id, expires_at, now),
    )
    get_db().commit()
    return token, expires_at


def get_active_access_token(token):
    if not isinstance(token, str) or not token or len(token) > 512:
        return None
    token_digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    row = get_db().execute(
        "SELECT u.id, u.nome, u.email, u.tipo, t.token_digest "
        "FROM auth_tokens AS t JOIN usuarios AS u ON u.id = t.usuario_id "
        "WHERE t.token_digest = ? AND t.expires_at > ? AND t.revoked_at IS NULL "
        "AND u.ativo = 1",
        (token_digest, int(time.time())),
    ).fetchone()
    if row is None:
        return None
    return {key: row[key] for key in ("id", "nome", "email", "tipo", "token_digest")}


def revogar_access_token(token_digest):
    cursor = get_db().execute(
        "UPDATE auth_tokens SET revoked_at = ? "
        "WHERE token_digest = ? AND revoked_at IS NULL",
        (int(time.time()), token_digest),
    )
    get_db().commit()
    return cursor.rowcount == 1


def inserir_pedido(usuario_id, total_centavos):
    total = _major_units(total_centavos)
    cursor = get_db().execute(
        "INSERT INTO pedidos (usuario_id, status, total, total_centavos) "
        "VALUES (?, 'pendente', ?, ?)",
        (usuario_id, total, total_centavos),
    )
    return cursor.lastrowid


def inserir_item_pedido(pedido_id, produto_id, quantidade, preco_unitario_centavos):
    preco_unitario = _major_units(preco_unitario_centavos)
    get_db().execute(
        "INSERT INTO itens_pedido "
        "(pedido_id, produto_id, quantidade, preco_unitario, preco_unitario_centavos) "
        "VALUES (?, ?, ?, ?, ?)",
        (pedido_id, produto_id, quantidade, preco_unitario,
         preco_unitario_centavos),
    )


def decrementar_estoque(produto_id, quantidade):
    cursor = get_db().execute(
        "UPDATE produtos SET estoque = estoque - ? WHERE id = ? AND estoque >= ?",
        (quantidade, produto_id, quantidade),
    )
    return cursor.rowcount == 1


def _listar_pedidos(where_clause="", params=(), limit=100, offset=0):
    # Apply LIMIT/OFFSET to parent orders before joining so every selected
    # order retains all of its line items.
    order_query = (
        "SELECT p.id, p.usuario_id, p.status, p.total_centavos, p.criado_em "
        "FROM pedidos AS p"
    )
    if where_clause:
        order_query += " WHERE " + where_clause
    order_query += " ORDER BY p.id DESC LIMIT ? OFFSET ?"

    sql = (
        "SELECT p.id AS pedido_id, p.usuario_id, p.status, p.total_centavos, "
        "p.criado_em, ip.produto_id, ip.quantidade, "
        "ip.preco_unitario_centavos, pr.nome AS produto_nome "
        f"FROM ({order_query}) AS p "
        "LEFT JOIN itens_pedido AS ip ON ip.pedido_id = p.id "
        "LEFT JOIN produtos AS pr ON pr.id = ip.produto_id "
        "ORDER BY p.id DESC, ip.id"
    )
    rows = get_db().execute(sql, (*params, limit, offset)).fetchall()

    pedidos = {}
    for row in rows:
        pedido_id = row["pedido_id"]
        if pedido_id not in pedidos:
            pedidos[pedido_id] = {
                "id": pedido_id,
                "usuario_id": row["usuario_id"],
                "status": row["status"],
                "total": _major_units(row["total_centavos"]),
                "criado_em": row["criado_em"],
                "itens": [],
            }
        if row["produto_id"] is not None:
            pedidos[pedido_id]["itens"].append({
                "produto_id": row["produto_id"],
                "produto_nome": row["produto_nome"] or "Desconhecido",
                "quantidade": row["quantidade"],
                "preco_unitario": _major_units(row["preco_unitario_centavos"]),
            })
    return list(pedidos.values())


def _count_pedidos(where_clause="", params=()):
    sql = "SELECT COUNT(*) FROM pedidos AS p"
    if where_clause:
        sql += " WHERE " + where_clause
    return get_db().execute(sql, params).fetchone()[0]


def get_pedidos_usuario(usuario_id, limit=100, offset=0):
    return _listar_pedidos("p.usuario_id = ?", (usuario_id,), limit, offset)


def get_todos_pedidos(limit=100, offset=0):
    return _listar_pedidos(limit=limit, offset=offset)


def count_pedidos_usuario(usuario_id):
    return _count_pedidos("p.usuario_id = ?", (usuario_id,))


def count_todos_pedidos():
    return _count_pedidos()


def _round_half_even_ratio(numerator, denominator):
    quotient, remainder = divmod(numerator, denominator)
    doubled_remainder = remainder * 2
    if doubled_remainder > denominator or (
        doubled_remainder == denominator and quotient % 2
    ):
        quotient += 1
    return quotient


def relatorio_vendas():
    db = get_db()
    total_pedidos = db.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0]
    # Python integers avoid SQLite SUM overflow when individually valid orders
    # accumulate beyond SQLite's signed 64-bit integer range.
    faturamento_centavos = sum(
        row[0] for row in db.execute("SELECT total_centavos FROM pedidos")
    )
    pendentes = db.execute(
        "SELECT COUNT(*) FROM pedidos WHERE status = ?", ("pendente",)
    ).fetchone()[0]
    aprovados = db.execute(
        "SELECT COUNT(*) FROM pedidos WHERE status = ?", ("aprovado",)
    ).fetchone()[0]
    cancelados = db.execute(
        "SELECT COUNT(*) FROM pedidos WHERE status = ?", ("cancelado",)
    ).fetchone()[0]

    desconto_centavos = 0
    if faturamento_centavos > 1_000_000:
        desconto_centavos = _round_half_even_ratio(faturamento_centavos * 10, 100)
    elif faturamento_centavos > 500_000:
        desconto_centavos = _round_half_even_ratio(faturamento_centavos * 5, 100)
    elif faturamento_centavos > 100_000:
        desconto_centavos = _round_half_even_ratio(faturamento_centavos * 2, 100)

    return {
        "total_pedidos": total_pedidos,
        "faturamento_bruto": _major_units(faturamento_centavos),
        "desconto_aplicavel": _major_units(desconto_centavos),
        "faturamento_liquido": _major_units(faturamento_centavos - desconto_centavos),
        "pedidos_pendentes": pendentes,
        "pedidos_aprovados": aprovados,
        "pedidos_cancelados": cancelados,
        "ticket_medio": _major_units(_round_half_even_ratio(
            faturamento_centavos, total_pedidos
        )) if total_pedidos else 0,
    }


def atualizar_status_pedido(pedido_id, novo_status):
    cursor = get_db().execute(
        "UPDATE pedidos SET status = ? WHERE id = ?", (novo_status, pedido_id)
    )
    get_db().commit()
    return cursor.rowcount > 0


def buscar_produtos(
    termo, categoria=None, preco_min_centavos=None, preco_max_centavos=None, limit=100
):
    clauses = []
    params = []
    if termo:
        clauses.append("(nome LIKE ? OR descricao LIKE ?)")
        search = f"%{termo}%"
        params.extend((search, search))
    if categoria:
        clauses.append("categoria = ?")
        params.append(categoria)
    if preco_min_centavos is not None:
        clauses.append("preco_centavos >= ?")
        params.append(preco_min_centavos)
    if preco_max_centavos is not None:
        clauses.append("preco_centavos <= ?")
        params.append(preco_max_centavos)

    sql = f"SELECT {_PRODUCT_COLUMNS} FROM produtos"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id LIMIT ?"
    rows = get_db().execute(sql, (*params, limit)).fetchall()
    return [_product_dict(row) for row in rows]
