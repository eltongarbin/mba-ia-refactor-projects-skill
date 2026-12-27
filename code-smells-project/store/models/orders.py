from ..database import get_db


def _list_orders(user_id=None):
    where = ' WHERE usuario_id=?' if user_id is not None else ''
    params = (user_id,) if user_id is not None else ()
    orders = [dict(row) | {'itens': []} for row in get_db().execute('SELECT * FROM pedidos' + where + ' ORDER BY id', params)]
    by_id = {order['id']: order for order in orders}
    # One joined query, not one query per order or item.
    for row in get_db().execute("""SELECT i.pedido_id, i.produto_id,
        COALESCE(p.nome, 'Desconhecido') AS produto_nome, i.quantidade, i.preco_unitario
        FROM itens_pedido i LEFT JOIN produtos p ON p.id=i.produto_id
        JOIN pedidos o ON o.id=i.pedido_id""" + (' WHERE o.usuario_id=?' if user_id is not None else '') + ' ORDER BY i.id', params):
        item = dict(row)
        order_id = item.pop('pedido_id')
        by_id[order_id]['itens'].append(item)
    return orders


def find(order_id):
    from ..validation import number
    number(order_id, 'Pedido ID', True, 1)
    return get_db().execute('SELECT * FROM pedidos WHERE id=?', (order_id,)).fetchone()


def sales_totals():
    return dict(get_db().execute("""SELECT COUNT(*) AS total_pedidos, COALESCE(SUM(total),0) AS faturamento,
        COALESCE(SUM(status='pendente'),0) AS pendentes, COALESCE(SUM(status='aprovado'),0) AS aprovados,
        COALESCE(SUM(status='cancelado'),0) AS cancelados FROM pedidos""").fetchone())


from contextlib import contextmanager


@contextmanager
def transaction():
    db = get_db()
    try:
        db.execute('BEGIN IMMEDIATE')
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise


def insert(user_id, total):
    return get_db().execute('INSERT INTO pedidos (usuario_id,total) VALUES (?,?)', (user_id,total)).lastrowid


def reserve(product_id, quantity):
    return get_db().execute('UPDATE produtos SET estoque=estoque-? WHERE id=? AND estoque>=?',
                            (quantity,product_id,quantity)).rowcount == 1


def add_item(order_id, product_id, quantity, price):
    get_db().execute('INSERT INTO itens_pedido (pedido_id,produto_id,quantidade,preco_unitario) VALUES (?,?,?,?)',
                      (order_id,product_id,quantity,price))


def restore_stock(order_id):
    get_db().execute("""UPDATE produtos SET estoque=estoque +
        (SELECT SUM(quantidade) FROM itens_pedido WHERE pedido_id=? AND produto_id=produtos.id)
        WHERE id IN (SELECT produto_id FROM itens_pedido WHERE pedido_id=?)""", (order_id,order_id))


def set_status(order_id, status):
    get_db().execute('UPDATE pedidos SET status=? WHERE id=?',(status,order_id))


def list_orders(user_id=None):
    if user_id is not None:
        from ..validation import number
        number(user_id, 'Usuario ID', True, 1)
    db = get_db()
    owns_transaction = not db.in_transaction
    if owns_transaction: db.execute('BEGIN')
    try:
        result = _list_orders(user_id)
        if owns_transaction: db.commit()
        return result
    except Exception:
        if owns_transaction: db.rollback()
        raise
