"""Explicit SQLite migration for exact-cent money and unique user emails.

Run this only against a disposable or explicitly approved database. It requires
an explicit existing database path and never chooses the application's default.
"""

import argparse
import math
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path


MIGRATION_VERSION = "002_integer_cents_and_unique_user_email"
_SQLITE_MAX_INTEGER = 2**63 - 1
_CENT_COLUMNS = {
    "produtos": ("preco_centavos", "preco"),
    "pedidos": ("total_centavos", "total"),
    "itens_pedido": ("preco_unitario_centavos", "preco_unitario"),
}


class MigrationSafetyError(ValueError):
    """Raised when legacy data cannot be migrated without guessing."""


def _exact_cents(value, table_name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MigrationSafetyError(
            f"Invalid legacy monetary value in {table_name}; migration aborted"
        )
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise MigrationSafetyError(
            f"Invalid legacy monetary value in {table_name}; migration aborted"
        ) from None
    if not amount.is_finite() or amount < 0:
        raise MigrationSafetyError(
            f"Invalid legacy monetary value in {table_name}; migration aborted"
        )
    if amount > Decimal(_SQLITE_MAX_INTEGER) / 100:
        raise MigrationSafetyError(
            f"Legacy monetary value exceeds SQLite integer range in {table_name}"
        )
    scaled = amount * 100
    if scaled != scaled.to_integral_value():
        raise MigrationSafetyError(
            f"Sub-cent legacy monetary value in {table_name}; migration aborted"
        )
    return int(scaled)


def _table_columns(connection, table_name):
    return {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def _has_unique_email_index(connection):
    indexes = connection.execute("PRAGMA index_list(usuarios)").fetchall()
    for index in indexes:
        if not index["unique"]:
            continue
        columns = connection.execute(
            f"PRAGMA index_info({index['name']})"
        ).fetchall()
        if [column["name"] for column in columns] == ["email"]:
            return True
    return False


def _line_totals(connection, item_rows):
    totals = {}
    line_counts = {}
    for row in item_rows:
        quantity = row["quantidade"]
        if type(quantity) is not int or quantity < 0:
            raise MigrationSafetyError(
                "Invalid legacy order quantity; migration aborted"
            )
        unit_cents = _exact_cents(row["preco_unitario"], "itens_pedido")
        totals[row["pedido_id"]] = (
            totals.get(row["pedido_id"], 0) + unit_cents * quantity
        )
        line_counts[row["pedido_id"]] = line_counts.get(row["pedido_id"], 0) + 1
        if totals[row["pedido_id"]] > _SQLITE_MAX_INTEGER:
            raise MigrationSafetyError(
                "Legacy order line total exceeds SQLite integer range"
            )
    return totals, line_counts


def _migrate_order_total(value, expected_cents, line_count):
    try:
        exact_cents = _exact_cents(value, "pedidos")
        if exact_cents != expected_cents:
            raise MigrationSafetyError(
                "Legacy order total does not match line items; migration aborted"
            )
        return exact_cents, False
    except MigrationSafetyError as error:
        if "Sub-cent" not in str(error):
            raise

    try:
        legacy_total = float(value)
    except (TypeError, ValueError, OverflowError):
        raise MigrationSafetyError(
            "Invalid legacy order total; migration aborted"
        ) from None
    if not math.isfinite(legacy_total):
        raise MigrationSafetyError("Invalid legacy order total; migration aborted")

    expected_major = expected_cents / 100
    tolerance = math.ulp(max(abs(legacy_total), abs(expected_major), 1.0)) * max(
        2, line_count + 1
    )
    if abs(legacy_total - expected_major) <= tolerance:
        return expected_cents, True
    raise MigrationSafetyError(
        "Legacy order total is not exact cents or matching line items; migration aborted"
    )


def migrate_legacy_money_and_email(connection):
    """Backfill cents and enforce email uniqueness in one SQLite transaction."""
    if connection.in_transaction:
        raise RuntimeError("Migration requires a connection with no active transaction")

    try:
        connection.execute("BEGIN IMMEDIATE")
        required = {
            "usuarios": {"id", "email"},
            "produtos": {"id", "preco"},
            "pedidos": {"id", "total"},
            "itens_pedido": {"id", "pedido_id", "quantidade", "preco_unitario"},
        }
        columns = {table: _table_columns(connection, table) for table in required}
        for table, expected in required.items():
            if not expected.issubset(columns[table]):
                raise MigrationSafetyError(
                    f"Expected legacy {table} schema; migration aborted"
                )

        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, "
            "applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        if connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (MIGRATION_VERSION,),
        ).fetchone():
            connection.commit()
            return {
                "version": MIGRATION_VERSION,
                "products_converted": 0,
                "orders_converted": 0,
                "items_converted": 0,
                "email_index_created": False,
            }

        duplicate = connection.execute(
            "SELECT 1 FROM usuarios WHERE email IS NOT NULL "
            "GROUP BY email HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone()
        if duplicate:
            raise MigrationSafetyError(
                "Duplicate legacy user emails; resolve duplicates separately before migration"
            )

        cent_columns_present = {
            table: cent_column in columns[table]
            for table, (cent_column, _) in _CENT_COLUMNS.items()
        }
        if any(cent_columns_present.values()) and not all(cent_columns_present.values()):
            raise MigrationSafetyError(
                "Partially migrated money schema; migration aborted"
            )
        already_has_cents = all(cent_columns_present.values())

        product_updates = []
        order_updates = []
        item_updates = []
        if already_has_cents:
            for table, (cent_column, _) in _CENT_COLUMNS.items():
                null_value = connection.execute(
                    f"SELECT 1 FROM {table} WHERE {cent_column} IS NULL LIMIT 1"
                ).fetchone()
                if null_value:
                    raise MigrationSafetyError(
                        f"Null cent value in {table}; migration aborted"
                    )
        else:
            products = connection.execute(
                "SELECT id, preco FROM produtos ORDER BY id"
            ).fetchall()
            product_updates = [
                (_exact_cents(row["preco"], "produtos"), row["id"])
                for row in products
            ]

            item_rows = connection.execute(
                "SELECT id, pedido_id, quantidade, preco_unitario "
                "FROM itens_pedido ORDER BY id"
            ).fetchall()
            item_updates = [
                (_exact_cents(row["preco_unitario"], "itens_pedido"), row["id"])
                for row in item_rows
            ]
            line_totals, line_counts = _line_totals(connection, item_rows)
            order_rows = connection.execute(
                "SELECT id, total FROM pedidos ORDER BY id"
            ).fetchall()
            order_ids = {row["id"] for row in order_rows}
            if any(pedido_id not in order_ids for pedido_id in line_totals):
                raise MigrationSafetyError(
                    "Orphaned legacy order item; migration aborted"
                )
            order_updates = []
            for row in order_rows:
                total_cents, _normalized = _migrate_order_total(
                    row["total"], line_totals.get(row["id"], 0),
                    line_counts.get(row["id"], 0),
                )
                order_updates.append((total_cents, row["id"]))

            for table, (cent_column, _) in _CENT_COLUMNS.items():
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN {cent_column} INTEGER"
                )
            for cents, row_id in product_updates:
                connection.execute(
                    "UPDATE produtos SET preco_centavos = ? WHERE id = ?",
                    (cents, row_id),
                )
            for cents, row_id in order_updates:
                connection.execute(
                    "UPDATE pedidos SET total_centavos = ? WHERE id = ?",
                    (cents, row_id),
                )
            for cents, row_id in item_updates:
                connection.execute(
                    "UPDATE itens_pedido SET preco_unitario_centavos = ? WHERE id = ?",
                    (cents, row_id),
                )

        email_index_created = not _has_unique_email_index(connection)
        if email_index_created:
            connection.execute(
                "CREATE UNIQUE INDEX idx_usuarios_email_unique ON usuarios(email)"
            )
        connection.execute(
            "INSERT INTO schema_migrations (version) VALUES (?)",
            (MIGRATION_VERSION,),
        )
        connection.commit()
        return {
            "version": MIGRATION_VERSION,
            "products_converted": len(product_updates),
            "orders_converted": len(order_updates),
            "items_converted": len(item_updates),
            "email_index_created": email_index_created,
        }
    except Exception:
        if connection.in_transaction:
            connection.rollback()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Migrate legacy SQLite money columns to integer cents and enforce "
            "unique user emails."
        )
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
    connection.row_factory = sqlite3.Row
    try:
        result = migrate_legacy_money_and_email(connection)
    finally:
        connection.close()
    print(
        "Migration {version}: products={products_converted}, "
        "orders={orders_converted}, items={items_converted}, "
        "email_index_created={email_index_created}".format(**result)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
