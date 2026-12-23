"""Explicit, transactional migrations for stored password credentials.

Run this module with an explicit disposable or approved database path. It never
chooses the application's default database implicitly.
"""

import argparse
import re
import sqlite3
from pathlib import Path

from werkzeug.security import generate_password_hash


MIGRATION_VERSION = "001_hash_legacy_plaintext_passwords"
_HASH_RE = re.compile(
    r"^(?:"
    r"pbkdf2:(?:sha1|sha256|sha512):[1-9][0-9]{0,7}|"
    r"scrypt:[1-9][0-9]{0,7}:[1-9][0-9]{0,3}:[1-9][0-9]{0,3}"
    r")\$[A-Za-z0-9]{8,64}\$[0-9a-fA-F]{32,256}$"
)
_HASH_PREFIXES = ("pbkdf2:", "scrypt:")


class AmbiguousPasswordValueError(ValueError):
    """Raised when a stored credential cannot safely be classified."""


def _classify_password(value):
    if not isinstance(value, str) or not value:
        return "ambiguous"
    if value.startswith(_HASH_PREFIXES):
        return "hash" if _HASH_RE.fullmatch(value) else "ambiguous"
    return "plaintext"


def migrate_legacy_passwords(connection):
    """Hash legacy plaintext values once, preserving recognized Werkzeug hashes.

    The caller must provide a connection to a disposable or explicitly approved
    database. This function owns one SQLite transaction and refuses to run
    inside a transaction already opened by its caller.
    """
    if connection.in_transaction:
        raise RuntimeError("Migration requires a connection with no active transaction")

    try:
        connection.execute("BEGIN IMMEDIATE")
        user_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(usuarios)")
        }
        if not {"id", "senha"}.issubset(user_columns):
            raise RuntimeError("Expected usuarios table with id and senha columns")

        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
            ")"
        )
        already_applied = connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (MIGRATION_VERSION,),
        ).fetchone()
        if already_applied:
            connection.commit()
            return {"version": MIGRATION_VERSION, "migrated": 0, "preserved": 0}

        users = connection.execute("SELECT id, senha FROM usuarios ORDER BY id").fetchall()
        plaintext_rows = []
        preserved = 0
        ambiguous_ids = []
        for user_id, stored_password in users:
            classification = _classify_password(stored_password)
            if classification == "plaintext":
                plaintext_rows.append((user_id, stored_password))
            elif classification == "hash":
                preserved += 1
            else:
                ambiguous_ids.append(user_id)

        if ambiguous_ids:
            raise AmbiguousPasswordValueError(
                "Ambiguous stored password value(s); migration aborted without changes"
            )

        # Compute hashes before issuing updates; a hashing error leaves no partial
        # credential changes, and SQLite rolls all updates back on any later error.
        updates = [
            (generate_password_hash(password), user_id, password)
            for user_id, password in plaintext_rows
        ]
        for password_hash, user_id, original_password in updates:
            cursor = connection.execute(
                "UPDATE usuarios SET senha = ? WHERE id = ? AND senha = ?",
                (password_hash, user_id, original_password),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("A user credential changed during migration")

        connection.execute(
            "INSERT INTO schema_migrations (version) VALUES (?)",
            (MIGRATION_VERSION,),
        )
        connection.commit()
        return {
            "version": MIGRATION_VERSION,
            "migrated": len(updates),
            "preserved": preserved,
        }
    except Exception:
        if connection.in_transaction:
            connection.rollback()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Hash legacy plaintext credentials in an explicitly selected SQLite database."
    )
    parser.add_argument(
        "--database",
        required=True,
        type=Path,
        help="Existing SQLite database path; no default database is selected",
    )
    args = parser.parse_args(argv)
    if not args.database.is_file():
        parser.error("database path must refer to an existing file")

    connection = sqlite3.connect(str(args.database), timeout=5)
    try:
        result = migrate_legacy_passwords(connection)
    finally:
        connection.close()
    print(
        "Migration {version}: migrated={migrated}, preserved_hashes={preserved}".format(
            **result
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
