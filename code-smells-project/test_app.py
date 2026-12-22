import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
import database
import models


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
        with self.app.app_context():
            self.user_id = models.criar_usuario(
                "Cliente Teste", "cliente@example.test", "senha-de-teste"
            )
            self.product_id = models.criar_produto(
                "Teclado teste", "Descrição", 120.0, 5, "informatica"
            )
            self.second_product_id = models.criar_produto(
                "Mouse teste", "Descrição", 50.0, 3, "informatica"
            )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_product_create_and_search_are_parameterized(self):
        response = self.client.post("/produtos", json={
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
        listing = self.client.get("/usuarios")
        detail = self.client.get(f"/usuarios/{self.user_id}")
        login = self.client.post("/login", json={
            "email": "cliente@example.test",
            "senha": "senha-de-teste",
        })
        for response in (listing, detail, login):
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"senha", response.data.lower())
            self.assertNotIn(b"senha-de-teste", response.data)

    def test_login_does_not_accept_sql_injection_as_credentials(self):
        response = self.client.post("/login", json={
            "email": "' OR 1=1 --",
            "senha": "qualquer",
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["sucesso"], False)

    def test_order_success_updates_stock_and_report(self):
        response = self.client.post("/pedidos", json={
            "usuario_id": self.user_id,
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
        self.assertEqual(len(listed[0]["itens"]), 2)
        report = self.client.get("/relatorios/vendas").get_json()["dados"]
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
            "usuario_id": self.user_id,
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
            "usuario_id": self.user_id,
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

    def test_admin_routes_are_fixed_rejections_without_database_access(self):
        with patch("database.get_db", side_effect=AssertionError("database must not be touched")):
            reset = self.client.post("/admin/reset-db", json={"anything": "ignored"})
            query = self.client.post("/admin/query", json={"sql": "DELETE FROM produtos"})
        for response in (reset, query):
            self.assertEqual(response.status_code, 410)
            self.assertEqual(response.get_json(), {
                "erro": "Endpoint administrativo desativado",
                "sucesso": False,
            })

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
