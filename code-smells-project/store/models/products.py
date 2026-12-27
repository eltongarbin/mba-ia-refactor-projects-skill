from ..database import get_db


def all_products(filters=()):
    clauses, values = [], []
    for sql, params in filters:
        clauses.append(sql)
        values.extend(params)
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    return [dict(row) for row in get_db().execute('SELECT * FROM produtos' + where + ' ORDER BY id', values)]


def find(product_id):
    from ..validation import number
    number(product_id, 'Produto ID', True, 1)
    row = get_db().execute('SELECT * FROM produtos WHERE id = ?', (product_id,)).fetchone()
    return dict(row) if row else None


def create(values):
    with get_db() as db:
        return db.execute('INSERT INTO produtos (nome,descricao,preco,estoque,categoria) VALUES (?,?,?,?,?)', values).lastrowid


def update(product_id, values):
    with get_db() as db:
        db.execute('UPDATE produtos SET nome=?,descricao=?,preco=?,estoque=?,categoria=? WHERE id=?', (*values, product_id))


def delete(product_id):
    with get_db() as db:
        db.execute('DELETE FROM produtos WHERE id=?', (product_id,))
