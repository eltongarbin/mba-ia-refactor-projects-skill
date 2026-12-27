from ..database import get_db


def counts():
    db = get_db()
    # Identifiers come exclusively from this fixed allowlist, never request data.
    return {name: db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0]
            for name in ('produtos','usuarios','pedidos')}


def reset():
    with get_db() as db:
        for table in ('itens_pedido','pedidos','produtos','usuarios'):
            db.execute('DELETE FROM ' + table)
