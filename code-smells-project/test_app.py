import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
import database
import models
from werkzeug.security import check_password_hash, generate_password_hash

from password_migrations import (
    AmbiguousPasswordValueError,
    MIGRATION_VERSION,
    migrate_legacy_passwords,
)


class StoreApiTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "isolated.sqlite")
        self.app = create_app({
            "TESTING": True,
            "DATABASE": self.database_path,
            "INITIALIZE_DATABASE": True,
            "SECRET_KEY": "test-only-secret",
        })
        self.client = self.app.test_client()
        self.anonymous_client = self.app.test_client()
        self.admin_client = self.app.test_client()
        with self.app.app_context():
            self.user_id = models.criar_usuario(
                "Cliente Teste", "cliente@example.test", "senha-de-teste"
            )
            self.admin_id = models.criar_usuario(
                "Admin Teste", "admin@example.test", "senha-admin"
            )
            database.get_db().execute(
                "UPDATE usuarios SET tipo = 'admin' WHERE id = ?", (self.admin_id,)
            )
            database.get_db().commit()
            self.customer_token, _ = models.criar_access_token(self.user_id, 3600)
            self.admin_token, _ = models.criar_access_token(self.admin_id, 3600)
            self.product_id = models.criar_produto(
                "Teclado teste", "Descrição", 120.0, 5, "informatica"
            )
            self.second_product_id = models.criar_produto(
                "Mouse teste", "Descrição", 50.0, 3, "informatica"
            )
        self.client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {self.customer_token}"
        self.admin_client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {self.admin_token}"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_product_create_and_search_are_parameterized(self):
        response = self.admin_client.post("/produtos", json={
            "nome": "Produto d'água",
            "descricao": "Texto com aspas ' e SQL-looking value",
            "preco": 19.5,
            "estoque": 2,
            "categoria": "geral",
        })
        self.assertEqual(response.status_code, 201)
        created_id = response.get_json()["dados"]["id"]
        detail = self.client.get(f"/produtos/{created_id}").get_json()["dados"]
        self.assertEqual(detail["nome"], "Produto d'água")

        search = self.client.get("/produtos/busca", query_string={"q": "' OR 1=1 --"})
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.get_json()["total"], 0)
        self.assertEqual(self.client.get("/produtos/busca?preco_min=abc").status_code, 400)

    def test_public_user_responses_never_include_password(self):
        listing = self.admin_client.get("/usuarios")
        detail = self.client.get(f"/usuarios/{self.user_id}")
        login = self.client.post("/login", json={
            "email": "cliente@example.test",
            "senha": "senha-de-teste",
        })
        for response in (listing, detail, login):
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"senha", response.data.lower())
            self.assertNotIn(b"senha-de-teste", response.data)

    def test_password_is_hashed_and_login_verifies_it(self):
        with self.app.app_context():
            stored_password = database.get_db().execute(
                "SELECT senha FROM usuarios WHERE id = ?", (self.user_id,)
            ).fetchone()["senha"]

        self.assertNotEqual(stored_password, "senha-de-teste")
        self.assertTrue(check_password_hash(stored_password, "senha-de-teste"))

        valid_login = self.client.post("/login", json={
            "email": "cliente@example.test",
            "senha": "senha-de-teste",
        })
        invalid_login = self.client.post("/login", json={
            "email": "cliente@example.test",
            "senha": "senha-incorreta",
        })
        self.assertEqual(valid_login.status_code, 200)
        self.assertEqual(invalid_login.status_code, 401)

    def test_login_issues_opaque_token_and_persists_only_its_digest(self):
        response = self.client.post("/login", json={
            "email": "cliente@example.test", "senha": "senha-de-teste",
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        token = body["access_token"]
        self.assertEqual(body["token_type"], "Bearer")
        self.assertNotIn("senha", body["dados"])
        self.assertGreaterEqual(len(token), 40)

        with self.app.app_context():
            row = database.get_db().execute(
                "SELECT token_digest, expires_at, revoked_at FROM auth_tokens "
                "WHERE usuario_id = ? ORDER BY criado_em DESC LIMIT 1",
                (self.user_id,),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertNotEqual(row["token_digest"], token)
        self.assertEqual(len(row["token_digest"]), 64)
        self.assertGreater(row["expires_at"], 0)
        self.assertIsNone(row["revoked_at"])

    def test_registration_ignores_role_and_active_state_fields(self):
        response = self.anonymous_client.post("/usuarios", json={
            "nome": "Registro Público",
            "email": "registro@example.test",
            "senha": "senha-nova",
            "tipo": "admin",
            "ativo": False,
            "is_admin": True,
        })
        self.assertEqual(response.status_code, 201)
        user_id = response.get_json()["dados"]["id"]
        with self.app.app_context():
            user = database.get_db().execute(
                "SELECT tipo, ativo FROM usuarios WHERE id = ?", (user_id,)
            ).fetchone()
        self.assertEqual(user["tipo"], "cliente")
        self.assertEqual(user["ativo"], 1)
        self.assertEqual(self.client.get(f"/usuarios/{user_id}").status_code, 404)

    def test_explicit_password_migration_hashes_plaintext_and_is_idempotent(self):
        legacy_password = "senha-legada"
        existing_hash_password = "senha-ja-hashada"
        with self.app.app_context():
            db = database.get_db()
            legacy_user_id = db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta legada", "legado@example.test", legacy_password, "cliente"),
            ).lastrowid
            db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Outra conta", "outra@example.test", "texto-legado", "cliente"),
            )
            existing_hash = generate_password_hash(existing_hash_password)
            hashed_user_id = db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta atual", "atual@example.test", existing_hash, "cliente"),
            ).lastrowid
            db.commit()

            migration_result = migrate_legacy_passwords(db)
            self.assertEqual(migration_result, {
                "version": MIGRATION_VERSION, "migrated": 2, "preserved": 3,
            })
            second_result = migrate_legacy_passwords(db)
            self.assertEqual(second_result, {
                "version": MIGRATION_VERSION, "migrated": 0, "preserved": 0,
            })
            migrated_password = db.execute(
                "SELECT senha FROM usuarios WHERE id = ?", (legacy_user_id,)
            ).fetchone()["senha"]
            preserved_password = db.execute(
                "SELECT senha FROM usuarios WHERE id = ?", (hashed_user_id,)
            ).fetchone()["senha"]

        self.assertTrue(check_password_hash(migrated_password, legacy_password))
        self.assertEqual(preserved_password, existing_hash)
        successful_login = self.client.post("/login", json={
            "email": "legado@example.test", "senha": legacy_password,
        })
        self.assertEqual(successful_login.status_code, 200)

    def test_plaintext_login_is_rejected_until_explicit_migration(self):
        legacy_password = "senha-legada"
        with self.app.app_context():
            db = database.get_db()
            db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta legada", "legado@example.test", legacy_password, "cliente"),
            )
            db.commit()

        response = self.client.post("/login", json={
            "email": "legado@example.test", "senha": legacy_password,
        })
        self.assertEqual(response.status_code, 401)
        with self.app.app_context():
            migrate_legacy_passwords(database.get_db())
        migrated_response = self.client.post("/login", json={
            "email": "legado@example.test", "senha": legacy_password,
        })
        self.assertEqual(migrated_response.status_code, 200)

    def test_password_migration_rejects_ambiguous_values_without_changes(self):
        with self.app.app_context():
            db = database.get_db()
            db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta legada", "legado@example.test", "plaintext-value", "cliente"),
            )
            db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta ambígua", "ambiguo@example.test", "pbkdf2:broken", "cliente"),
            )
            db.commit()

            with self.assertRaises(AmbiguousPasswordValueError):
                migrate_legacy_passwords(db)

            stored_password = db.execute(
                "SELECT senha FROM usuarios WHERE email = ?", ("legado@example.test",)
            ).fetchone()["senha"]
            migration_table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
            ).fetchone()

        self.assertEqual(stored_password, "plaintext-value")
        self.assertIsNone(migration_table)

    def test_password_migration_rolls_back_on_update_failure(self):
        with self.app.app_context():
            db = database.get_db()
            first_id = db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta um", "um@example.test", "plaintext-one", "cliente"),
            ).lastrowid
            second_id = db.execute(
                "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
                ("Conta dois", "dois@example.test", "plaintext-two", "cliente"),
            ).lastrowid
            db.commit()
            db.execute(
                f"CREATE TRIGGER fail_second_password_update BEFORE UPDATE OF senha ON usuarios "
                f"WHEN NEW.id = {int(second_id)} BEGIN SELECT RAISE(ABORT, 'simulated failure'); END"
            )
            db.commit()

            with self.assertRaises(sqlite3.IntegrityError):
                migrate_legacy_passwords(db)

            credentials = db.execute(
                "SELECT id, senha FROM usuarios WHERE id IN (?, ?) ORDER BY id",
                (first_id, second_id),
            ).fetchall()
            migration_table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
            ).fetchone()

        self.assertEqual(
            [(row["id"], row["senha"]) for row in credentials],
            [(first_id, "plaintext-one"), (second_id, "plaintext-two")],
        )
        self.assertIsNone(migration_table)

    def test_login_does_not_accept_sql_injection_as_credentials(self):
        response = self.client.post("/login", json={
            "email": "' OR 1=1 --",
            "senha": "qualquer",
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["sucesso"], False)

    def test_order_success_updates_stock_and_report(self):
        response = self.client.post("/pedidos", json={
            "usuario_id": self.admin_id,
            "itens": [
                {"produto_id": self.product_id, "quantidade": 2},
                {"produto_id": self.second_product_id, "quantidade": 1},
            ],
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["dados"]["total"], 290.0)
        self.assertEqual(
            self.client.get(f"/produtos/{self.product_id}").get_json()["dados"]["estoque"],
            3,
        )
        order_id = response.get_json()["dados"]["pedido_id"]
        listed = self.client.get(f"/pedidos/usuario/{self.user_id}").get_json()["dados"]
        self.assertEqual(listed[0]["id"], order_id)
        self.assertEqual(listed[0]["usuario_id"], self.user_id)
        self.assertEqual(len(listed[0]["itens"]), 2)
        report = self.admin_client.get("/relatorios/vendas").get_json()["dados"]
        self.assertEqual(report["total_pedidos"], 1)
        self.assertEqual(report["faturamento_bruto"], 290.0)

    def test_order_limit_does_not_truncate_joined_item_lines(self):
        with self.app.app_context():
            order_id = models.inserir_pedido(self.user_id, 101 * 120.0)
            for _ in range(101):
                models.inserir_item_pedido(order_id, self.product_id, 1, 120.0)
            database.get_db().commit()

        response = self.client.get(f"/pedidos/usuario/{self.user_id}")
        self.assertEqual(response.status_code, 200)
        orders = response.get_json()["dados"]
        self.assertEqual(len(orders), 1)
        self.assertEqual(len(orders[0]["itens"]), 101)

    def test_invalid_order_quantity_is_rejected_without_writes(self):
        response = self.client.post("/pedidos", json={
            "usuario_id": self.admin_id,
            "itens": [{"produto_id": self.product_id, "quantidade": -1}],
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._row_count("pedidos"), 0)
        self.assertEqual(self._row_count("itens_pedido"), 0)

    def test_failed_order_item_write_rolls_back_order_and_stock(self):
        with patch("services.models.decrementar_estoque", side_effect=RuntimeError("simulated failure")):
            with self.assertLogs(self.app.logger.name, level="ERROR"):
                response = self.client.post("/pedidos", json={
                    "usuario_id": self.user_id,
                    "itens": [{"produto_id": self.product_id, "quantidade": 2}],
                })
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"erro": "Erro interno do servidor"})
        self.assertEqual(self._row_count("pedidos"), 0)
        self.assertEqual(self._row_count("itens_pedido"), 0)
        self.assertEqual(
            self.client.get(f"/produtos/{self.product_id}").get_json()["dados"]["estoque"],
            5,
        )

    def test_duplicate_product_lines_cannot_overdraw_stock(self):
        response = self.client.post("/pedidos", json={
            "usuario_id": self.admin_id,
            "itens": [
                {"produto_id": self.product_id, "quantidade": 4},
                {"produto_id": self.product_id, "quantidade": 2},
            ],
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._row_count("pedidos"), 0)
        self.assertEqual(
            self.client.get(f"/produtos/{self.product_id}").get_json()["dados"]["estoque"],
            5,
        )

    def test_admin_routes_require_auth_then_return_fixed_rejections(self):
        for path in ("/admin/reset-db", "/admin/query"):
            response = self.anonymous_client.post(path, json={"sql": "ignored"})
            self.assertEqual(response.status_code, 401)

        with patch("controllers.get_db", side_effect=AssertionError("database must not be touched")), \
                patch("flask.Request.get_json", side_effect=AssertionError("body must not be read")):
            reset = self.admin_client.post("/admin/reset-db", json={"anything": "ignored"})
            query = self.admin_client.post("/admin/query", json={"sql": "DELETE FROM produtos"})
        for response in (reset, query):
            self.assertEqual(response.status_code, 410)
            self.assertEqual(response.get_json(), {
                "erro": "Endpoint administrativo desativado",
                "sucesso": False,
            })

    def test_customer_cannot_use_admin_only_routes(self):
        denied_responses = [
            self.client.get("/usuarios"),
            self.client.get("/pedidos"),
            self.client.get("/relatorios/vendas"),
            self.client.post("/produtos", json={
                "nome": "Produto negado", "preco": 1, "estoque": 1,
            }),
            self.client.put(f"/produtos/{self.product_id}", json={
                "nome": "Produto teste", "preco": 120, "estoque": 5,
            }),
            self.client.delete(f"/produtos/{self.product_id}"),
            self.client.put("/pedidos/1/status", json={"status": "aprovado"}),
        ]
        self.assertTrue(all(response.status_code == 403 for response in denied_responses))

    def test_unauthenticated_routes_are_blocked_except_health_registration_login(self):
        protected_responses = [
            self.anonymous_client.get("/"),
            self.anonymous_client.get("/produtos"),
            self.anonymous_client.get("/produtos/busca"),
            self.anonymous_client.get(f"/produtos/{self.product_id}"),
            self.anonymous_client.get(f"/usuarios/{self.user_id}"),
            self.anonymous_client.post("/pedidos", json={"itens": []}),
            self.anonymous_client.get("/pedidos"),
            self.anonymous_client.get(f"/pedidos/usuario/{self.user_id}"),
            self.anonymous_client.get("/relatorios/vendas"),
            self.anonymous_client.post("/logout"),
        ]
        for response in protected_responses:
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers.get("WWW-Authenticate"), "Bearer")
        self.assertEqual(self.anonymous_client.get("/health").status_code, 200)
        self.assertEqual(self.anonymous_client.post("/login", json={}).status_code, 400)
        self.assertEqual(self.anonymous_client.post("/usuarios", json={}).status_code, 400)

    def test_expired_and_revoked_tokens_are_rejected(self):
        import hashlib
        import time

        with self.app.app_context():
            expired_token, _ = models.criar_access_token(self.user_id, 3600)
            digest = hashlib.sha256(expired_token.encode("utf-8")).hexdigest()
            database.get_db().execute(
                "UPDATE auth_tokens SET expires_at = ? WHERE token_digest = ?",
                (int(time.time()) - 1, digest),
            )
            database.get_db().commit()
        expired_client = self.app.test_client()
        expired_client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {expired_token}"
        self.assertEqual(expired_client.get("/produtos").status_code, 401)

        response = self.client.post("/logout")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/produtos").status_code, 401)

    def test_disabled_account_invalidates_existing_token_and_login(self):
        with self.app.app_context():
            database.get_db().execute(
                "UPDATE usuarios SET ativo = 0 WHERE id = ?", (self.user_id,)
            )
            database.get_db().commit()

        protected_requests = [
            self.client.get("/"),
            self.client.get("/produtos"),
            self.client.get(f"/usuarios/{self.user_id}"),
            self.client.post("/pedidos", json={"itens": [{
                "produto_id": self.product_id, "quantidade": 1,
            }]}),
            self.client.post("/logout"),
            self.client.post("/admin/reset-db"),
        ]
        self.assertTrue(all(response.status_code == 401 for response in protected_requests))
        login = self.anonymous_client.post("/login", json={
            "email": "cliente@example.test", "senha": "senha-de-teste",
        })
        self.assertEqual(login.status_code, 401)

    def test_customers_cannot_read_another_users_profile_or_orders(self):
        with self.app.app_context():
            other_user_id = models.criar_usuario(
                "Outro Cliente", "outro@example.test", "senha-outro"
            )
        self.assertEqual(self.client.get(f"/usuarios/{other_user_id}").status_code, 404)
        self.assertEqual(
            self.client.get(f"/pedidos/usuario/{other_user_id}").status_code, 404
        )
        self.assertEqual(
            self.admin_client.get(f"/usuarios/{other_user_id}").status_code, 200
        )

    def test_health_exposes_only_minimal_status(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body, {
            "status": "ok", "database": "connected", "versao": "1.0.0"
        })
        self.assertNotIn("secret_key", body)
        self.assertNotIn("db_path", body)
        self.assertNotIn("counts", body)

    def test_app_startup_does_not_initialize_database_implicitly(self):
        database_path = os.path.join(self.temp_dir.name, "startup.sqlite")
        app = create_app({
            "TESTING": True,
            "DATABASE": database_path,
            "SECRET_KEY": "test-only-secret",
        })
        self.assertFalse(os.path.exists(database_path))

        result = app.test_cli_runner().invoke(args=["init-db"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertTrue(os.path.exists(database_path))
        with sqlite3.connect(database_path) as connection:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        self.assertIn("usuarios", tables)
        self.assertIn("auth_tokens", tables)

    def _row_count(self, table_name):
        allowed_tables = {"pedidos", "itens_pedido"}
        self.assertIn(table_name, allowed_tables)
        connection = sqlite3.connect(self.database_path)
        try:
            return connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
