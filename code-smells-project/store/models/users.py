from ..database import get_db

PUBLIC_COLUMNS = 'id,nome,email,tipo,criado_em'


def all_users():
    return [dict(row) for row in get_db().execute('SELECT ' + PUBLIC_COLUMNS + ' FROM usuarios ORDER BY id')]


def find(user_id):
    from ..validation import number
    number(user_id, 'Usuario ID', True, 1)
    row = get_db().execute('SELECT ' + PUBLIC_COLUMNS + ' FROM usuarios WHERE id=?', (user_id,)).fetchone()
    return dict(row) if row else None


def by_email(email):
    from ..errors import DomainError
    rows = get_db().execute('SELECT * FROM usuarios WHERE lower(trim(email))=? LIMIT 2', (email,)).fetchall()
    if len(rows) > 1:
        raise DomainError('Email legado ambíguo; saneamento administrativo necessário', 409)
    return rows[0] if rows else None


def create(name, email, password):
    with get_db() as db:
        return db.execute('INSERT INTO usuarios (nome,email,senha,tipo) VALUES (?,?,?,?)',
                          (name, email, password, 'cliente')).lastrowid


def update_hash(user_id, password_hash):
    with get_db() as db:
        db.execute('UPDATE usuarios SET senha=? WHERE id=?', (password_hash, user_id))
