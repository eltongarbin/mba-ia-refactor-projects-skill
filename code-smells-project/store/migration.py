"""Offline, atomic migration preserving IDs, with a protected pre-MVC backup."""
import argparse
import os
from pathlib import Path
import sqlite3
import tempfile
from werkzeug.security import generate_password_hash
from .database import SCHEMA

COLUMNS = {
    'produtos': 'id,nome,descricao,preco,estoque,categoria,ativo,criado_em',
    'usuarios': 'id,nome,email,senha,tipo,criado_em',
    'pedidos': 'id,usuario_id,status,total,criado_em',
    'itens_pedido': 'id,pedido_id,produto_id,quantidade,preco_unitario',
}


def migrate(filename):
    """Run only with the application stopped; reject conflicts without changing source."""
    path = Path(filename).resolve()
    if not path.is_file(): raise ValueError('Banco de origem não encontrado')
    backup_path = path.with_name(path.name + '.pre-mvc.bak')
    if backup_path.exists(): raise ValueError('Backup já existe; não será sobrescrito')
    descriptor, target_name = tempfile.mkstemp(prefix='.mvc-', suffix='.db', dir=path.parent)
    os.close(descriptor)
    source = sqlite3.connect(path)
    target = sqlite3.connect(target_name)
    try:
        backup_descriptor = os.open(backup_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(backup_descriptor)
        with sqlite3.connect(backup_path) as backup:
            source.backup(backup)
        os.chmod(backup_path, 0o600)
        target.execute('PRAGMA foreign_keys=ON')
        target.executescript(SCHEMA)
        for table, columns in COLUMNS.items():
            names = columns.split(',')
            for row in source.execute('SELECT ' + columns + ' FROM ' + table):
                values = list(row)
                if table == 'usuarios':
                    values[names.index('email')] = values[names.index('email')].strip().lower()
                    index = names.index('senha')
                    if not values[index].startswith(('scrypt:', 'pbkdf2:')):
                        values[index] = generate_password_hash(values[index])
                target.execute('INSERT INTO ' + table + ' (' + columns + ') VALUES (' + ','.join('?' for _ in names) + ')', values)
        if target.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('Referências inconsistentes no banco')
        target.commit()
        source.close();target.close()
        os.chmod(target_name, 0o600)
        os.replace(target_name, path)
        return backup_path
    finally:
        source.close();target.close()
        Path(target_name).unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database',help='Aplicação deve estar parada; backup protegido é obrigatório')
    args=parser.parse_args()
    try:
        migrate(args.database)
    except (sqlite3.Error, ValueError, OSError):
        parser.exit(1,'Migração recusada. Origem preservada; verifique duplicidades, órfãos e permissões.\n')
    print('Migração concluída; IDs preservados e backup .pre-mvc.bak criado (0600)')


if __name__=='__main__':main()
