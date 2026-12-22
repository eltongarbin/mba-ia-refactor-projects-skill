"""SQLite persistence functions for the store API."""

from database import get_db


_PRODUCT_COLUMNS = "id, nome, descricao, preco, estoque, categoria, ativo, criado_em"


def _product_dict(row):
    if row is None:
        return None
    return {key: row[key] for key in (
        "id", "nome", "descricao", "preco", "estoque", "categoria", "ativo", "criado_em"
    )}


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


def criar_produto(nome, descricao, preco, estoque, categoria):
    cursor = get_db().execute(
        "INSERT INTO produtos (nome, descricao, preco, estoque, categoria) "
        "VALUES (?, ?, ?, ?, ?)",
        (nome, descricao, preco, estoque, categoria),
    )
    get_db().commit()
    return cursor.lastrowid


def atualizar_produto(product_id, nome, descricao, preco, estoque, categoria):
    cursor = get_db().execute(
        "UPDATE produtos SET nome = ?, descricao = ?, preco = ?, estoque = ?, categoria = ? "
        "WHERE id = ?",
        (nome, descricao, preco, estoque, categoria, product_id),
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
    row = get_db().execute(
        "SELECT id, nome, email, tipo FROM usuarios WHERE email = ? AND senha = ?",
        (email, senha),
    ).fetchone()
    return dict(row) if row else None


def criar_usuario(nome, email, senha, tipo="cliente"):
    cursor = get_db().execute(
        "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
        (nome, email, senha, tipo),
    )
    get_db().commit()
    return cursor.lastrowid


def inserir_pedido(usuario_id, total):
    cursor = get_db().execute(
        "INSERT INTO pedidos (usuario_id, status, total) VALUES (?, 'pendente', ?)",
        (usuario_id, total),
    )
    return cursor.lastrowid


def inserir_item_pedido(pedido_id, produto_id, quantidade, preco_unitario):
    get_db().execute(
        "INSERT INTO itens_pedido (pedido_id, produto_id, quantidade, preco_unitario) "
        "VALUES (?, ?, ?, ?)",
        (pedido_id, produto_id, quantidade, preco_unitario),
    )


def decrementar_estoque(produto_id, quantidade):
    cursor = get_db().execute(
        "UPDATE produtos SET estoque = estoque - ? WHERE id = ? AND estoque >= ?",
        (quantidade, produto_id, quantidade),
    )
    return cursor.rowcount == 1


def _listar_pedidos(where_clause="", params=(), limit=100):
    # Apply the cap to parent orders before joining their lines; limiting the
    # joined rows could silently truncate an order with more than `limit` items.
    order_query = "SELECT p.id, p.usuario_id, p.status, p.total, p.criado_em FROM pedidos AS p"
    if where_clause:
        order_query += " WHERE " + where_clause
    order_query += " ORDER BY p.id DESC LIMIT ?"

    sql = (
        "SELECT p.id AS pedido_id, p.usuario_id, p.status, p.total, p.criado_em, "
        "ip.produto_id, ip.quantidade, ip.preco_unitario, pr.nome AS produto_nome "
        f"FROM ({order_query}) AS p "
        "LEFT JOIN itens_pedido AS ip ON ip.pedido_id = p.id "
        "LEFT JOIN produtos AS pr ON pr.id = ip.produto_id "
        "ORDER BY p.id DESC, ip.id"
    )
    rows = get_db().execute(sql, (*params, limit)).fetchall()

    pedidos = {}
    for row in rows:
        pedido_id = row["pedido_id"]
        if pedido_id not in pedidos:
            pedidos[pedido_id] = {
                "id": pedido_id,
                "usuario_id": row["usuario_id"],
                "status": row["status"],
                "total": row["total"],
                "criado_em": row["criado_em"],
                "itens": [],
            }
        if row["produto_id"] is not None:
            pedidos[pedido_id]["itens"].append({
                "produto_id": row["produto_id"],
                "produto_nome": row["produto_nome"] or "Desconhecido",
                "quantidade": row["quantidade"],
                "preco_unitario": row["preco_unitario"],
            })
    return list(pedidos.values())


def get_pedidos_usuario(usuario_id, limit=100):
    return _listar_pedidos("p.usuario_id = ?", (usuario_id,), limit)


def get_todos_pedidos(limit=100):
    return _listar_pedidos(limit=limit)


def relatorio_vendas():
    db = get_db()
    total_pedidos = db.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0]
    faturamento = db.execute("SELECT COALESCE(SUM(total), 0) FROM pedidos").fetchone()[0]
    pendentes = db.execute(
        "SELECT COUNT(*) FROM pedidos WHERE status = ?", ("pendente",)
    ).fetchone()[0]
    aprovados = db.execute(
        "SELECT COUNT(*) FROM pedidos WHERE status = ?", ("aprovado",)
    ).fetchone()[0]
    cancelados = db.execute(
        "SELECT COUNT(*) FROM pedidos WHERE status = ?", ("cancelado",)
    ).fetchone()[0]

    desconto = 0
    if faturamento > 10000:
        desconto = faturamento * 0.1
    elif faturamento > 5000:
        desconto = faturamento * 0.05
    elif faturamento > 1000:
        desconto = faturamento * 0.02

    return {
        "total_pedidos": total_pedidos,
        "faturamento_bruto": round(faturamento, 2),
        "desconto_aplicavel": round(desconto, 2),
        "faturamento_liquido": round(faturamento - desconto, 2),
        "pedidos_pendentes": pendentes,
        "pedidos_aprovados": aprovados,
        "pedidos_cancelados": cancelados,
        "ticket_medio": round(faturamento / total_pedidos, 2) if total_pedidos else 0,
    }


def atualizar_status_pedido(pedido_id, novo_status):
    cursor = get_db().execute(
        "UPDATE pedidos SET status = ? WHERE id = ?", (novo_status, pedido_id)
    )
    get_db().commit()
    return cursor.rowcount > 0


def buscar_produtos(termo, categoria=None, preco_min=None, preco_max=None, limit=100):
    clauses = []
    params = []
    if termo:
        clauses.append("(nome LIKE ? OR descricao LIKE ?)")
        search = f"%{termo}%"
        params.extend((search, search))
    if categoria:
        clauses.append("categoria = ?")
        params.append(categoria)
    if preco_min is not None:
        clauses.append("preco >= ?")
        params.append(preco_min)
    if preco_max is not None:
        clauses.append("preco <= ?")
        params.append(preco_max)

    sql = f"SELECT {_PRODUCT_COLUMNS} FROM produtos"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id LIMIT ?"
    rows = get_db().execute(sql, (*params, limit)).fetchall()
    return [_product_dict(row) for row in rows]
