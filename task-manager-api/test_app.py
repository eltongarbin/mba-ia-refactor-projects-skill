"""Isolated API regression tests; all database state is in-memory."""

import hashlib
import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from sqlalchemy import inspect

from app import create_app
from database import db
from models.task import Task
from models.user import User
from services.notification_service import NotificationService


class TaskManagerApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-not-a-production-secret",
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "DEFAULT_PAGE_SIZE": 2,
                "MAX_PAGE_SIZE": 4,
            }
        )
        self.context = self.app.app_context()
        self.context.push()
        self.schema_empty_before_initialization = not inspect(db.engine).get_table_names()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def create_user(self, email="person@example.test", password="test-password"):
        response = self.client.post(
            "/users",
            json={"name": "Test Person", "email": email, "password": password},
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def create_task(self, title, user_id=None, category_id=None, **extra):
        body = {"title": title, "user_id": user_id, "category_id": category_id}
        body.update(extra)
        response = self.client.post("/tasks", json=body)
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def test_factory_does_not_create_schema_until_explicit_initialization(self):
        self.assertTrue(self.schema_empty_before_initialization)
        self.assertTrue(inspect(db.engine).get_table_names())

    def test_password_hashing_public_serialization_and_login_contract(self):
        response = self.client.post(
            "/users",
            json={"name": "Test Person", "email": "person@example.test", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.get_json())
        user = User.query.filter_by(email="person@example.test").one()
        self.assertNotEqual(user.password, "test-password")
        self.assertTrue(user.check_password("test-password"))
        self.assertFalse(user.password_needs_rehash())

        login = self.client.post(
            "/login", json={"email": "person@example.test", "password": "test-password"}
        )
        self.assertEqual(login.status_code, 200)
        self.assertNotIn("token", login.get_json())
        self.assertNotIn("password", login.get_json()["user"])

        for path in ("/users", f"/users/{user.id}"):
            payload = self.client.get(path).get_json()
            records = payload if isinstance(payload, list) else [payload]
            for record in records:
                self.assertNotIn("password", record)

    def test_legacy_md5_login_rehashes_without_exposing_hash(self):
        user = User(
            name="Legacy Person",
            email="legacy@example.test",
            password=hashlib.md5(b"legacy-pass").hexdigest(),
        )
        db.session.add(user)
        db.session.commit()

        response = self.client.post(
            "/login", json={"email": "legacy@example.test", "password": "legacy-pass"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("password", response.get_json()["user"])
        self.assertTrue(user.check_password("legacy-pass"))
        self.assertFalse(user.password_needs_rehash())
        self.assertNotEqual(user.password, hashlib.md5(b"legacy-pass").hexdigest())

    def test_public_user_creation_and_updates_cannot_assign_privileges(self):
        rejected = self.client.post(
            "/users",
            json={
                "name": "Admin Attempt",
                "email": "admin@example.test",
                "password": "test-password",
                "role": "admin",
            },
        )
        self.assertEqual(rejected.status_code, 403)
        user = self.create_user()
        self.assertEqual(user["role"], "user")

        response = self.client.put(f"/users/{user['id']}", json={"active": False})
        self.assertEqual(response.status_code, 403)
        response = self.client.put(f"/users/{user['id']}", json={"role": "admin"})
        self.assertEqual(response.status_code, 403)
        account = db.session.get(User, user["id"])
        self.assertEqual(account.role, "user")
        original_hash = account.password

        response = self.client.put(
            f"/users/{user['id']}", json={"password": "attacker-chosen-password"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(account.password, original_hash)
        self.assertTrue(account.check_password("test-password"))
        self.assertFalse(account.check_password("attacker-chosen-password"))

    def test_collections_and_nested_tasks_are_bounded_and_report_totals(self):
        user = self.create_user()
        category = self.client.post("/categories", json={"name": "Planning"}).get_json()
        for index in range(3):
            self.create_task(f"Task {index}", user["id"], category["id"])

        tasks = self.client.get("/tasks?limit=2&offset=1")
        self.assertEqual(tasks.status_code, 200)
        self.assertEqual(len(tasks.get_json()), 2)
        self.assertEqual(tasks.headers["X-Total-Count"], "3")

        users = self.client.get("/users?limit=1")
        self.assertEqual(len(users.get_json()), 1)
        self.assertEqual(users.headers["X-Total-Count"], "1")

        categories = self.client.get("/categories?limit=1")
        self.assertEqual(len(categories.get_json()), 1)
        self.assertEqual(categories.headers["X-Total-Count"], "1")

        detail = self.client.get(f"/users/{user['id']}?limit=1")
        self.assertEqual(len(detail.get_json()["tasks"]), 1)
        self.assertEqual(detail.get_json()["tasks_total"], 3)
        self.assertTrue(detail.get_json()["tasks_truncated"])

        user_tasks = self.client.get(f"/users/{user['id']}/tasks?limit=2")
        self.assertEqual(len(user_tasks.get_json()), 2)
        self.assertEqual(user_tasks.headers["X-Total-Count"], "3")

    def test_search_pagination_and_invalid_numeric_parameters(self):
        self.create_task("Findable task")
        response = self.client.get("/tasks/search?q=Findable&limit=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()), 1)
        self.assertEqual(response.headers["X-Total-Count"], "1")

        for query in (
            "/tasks/search?priority=not-a-number",
            "/tasks/search?user_id=0",
            "/tasks?limit=5",
            "/tasks?offset=-1",
        ):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(query).status_code, 400)

    def test_category_update_requires_valid_json_object(self):
        category = self.client.post("/categories", json={"name": "Planning"}).get_json()
        for payload in (None, "{invalid-json"):
            with self.subTest(payload=payload):
                response = self.client.put(
                    f"/categories/{category['id']}",
                    data=payload,
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)

        for payload in ({}, {"unknown": "ignored"}):
            with self.subTest(payload=payload):
                response = self.client.put(f"/categories/{category['id']}", json=payload)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/categories").get_json()[0]["name"], "Planning")

        response = self.client.put(f"/categories/{category['id']}", json={"name": "Updated"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["name"], "Updated")

    def test_reports_aggregate_counts_without_changing_task_shape(self):
        user = self.create_user()
        category = self.client.post("/categories", json={"name": "Planning"}).get_json()
        self.create_task("Completed", user["id"], category["id"], status="done", priority=1)
        self.create_task("Pending", user["id"], category["id"], status="pending", priority=3)

        report = self.client.get("/reports/summary?limit=1").get_json()
        self.assertEqual(report["overview"]["total_tasks"], 2)
        self.assertEqual(report["tasks_by_status"]["done"], 1)
        self.assertEqual(len(report["user_productivity"]), 1)
        self.assertEqual(report["user_productivity"][0]["total_tasks"], 2)

        user_report = self.client.get(f"/reports/user/{user['id']}")
        self.assertEqual(user_report.status_code, 200)
        self.assertEqual(user_report.get_json()["statistics"]["total_tasks"], 2)
        self.assertEqual(user_report.get_json()["statistics"]["completion_rate"], 50.0)

    def test_overdue_rule_is_strict_and_excludes_done_and_cancelled(self):
        class FrozenDateTime(datetime):
            @classmethod
            def utcnow(cls):
                return datetime(2030, 1, 2, 12, 0, 0)

        due = datetime(2030, 1, 2, 11, 59, 59)
        with patch("models.task.datetime", FrozenDateTime):
            self.assertTrue(Task(due_date=due, status="pending").is_overdue())
            self.assertFalse(Task(due_date=FrozenDateTime.utcnow(), status="pending").is_overdue())
            self.assertFalse(Task(due_date=due, status="done").is_overdue())
            self.assertFalse(Task(due_date=due, status="cancelled").is_overdue())

    def test_failed_write_rolls_back_in_memory_session(self):
        with patch("sqlalchemy.orm.Session.commit", side_effect=RuntimeError("forced rollback test")):
            response = self.client.post("/tasks", json={"title": "Temporary task"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(Task.query.filter_by(title="Temporary task").count(), 0)

    def test_smtp_fails_closed_without_configuration_and_is_mockable(self):
        with patch.dict("os.environ", {}, clear=True):
            service = NotificationService()
        with patch("services.notification_service.smtplib.SMTP") as smtp:
            self.assertFalse(service.send_email("x@example.test", "Subject", "Body"))
            smtp.assert_not_called()

        service = NotificationService(
            {"SMTP_HOST": "smtp.test.invalid", "SMTP_PORT": 587, "SMTP_USER": "test-user", "SMTP_PASSWORD": "test-pass"}
        )
        fake_server = Mock()
        fake_server.sendmail.return_value = {}
        with patch("services.notification_service.smtplib.SMTP", return_value=fake_server) as smtp:
            self.assertTrue(service.send_email("x@example.test", "Subject", "Body"))
        smtp.assert_called_once_with("smtp.test.invalid", 587, timeout=10.0)
        fake_server.starttls.assert_called_once_with()
        fake_server.login.assert_called_once_with("test-user", "test-pass")
        fake_server.quit.assert_called_once_with()

    def test_all_original_route_method_pairs_remain_registered(self):
        registered = {
            (rule.rule, method)
            for rule in self.app.url_map.iter_rules()
            for method in rule.methods
            if method not in {"HEAD", "OPTIONS"}
        }
        expected = {
            ("/", "GET"),
            ("/health", "GET"),
            ("/tasks", "GET"),
            ("/tasks", "POST"),
            ("/tasks/<int:task_id>", "GET"),
            ("/tasks/<int:task_id>", "PUT"),
            ("/tasks/<int:task_id>", "DELETE"),
            ("/tasks/search", "GET"),
            ("/tasks/stats", "GET"),
            ("/users", "GET"),
            ("/users", "POST"),
            ("/users/<int:user_id>", "GET"),
            ("/users/<int:user_id>", "PUT"),
            ("/users/<int:user_id>", "DELETE"),
            ("/users/<int:user_id>/tasks", "GET"),
            ("/login", "POST"),
            ("/reports/summary", "GET"),
            ("/reports/user/<int:user_id>", "GET"),
            ("/categories", "GET"),
            ("/categories", "POST"),
            ("/categories/<int:cat_id>", "PUT"),
            ("/categories/<int:cat_id>", "DELETE"),
        }
        self.assertEqual(len(expected), 22)
        self.assertTrue(expected.issubset(registered), expected - registered)

    def test_all_route_methods_respond_with_synthetic_data(self):
        user = self.create_user()
        user_id = user["id"]
        category_response = self.client.post("/categories", json={"name": "Route smoke"})
        self.assertEqual(category_response.status_code, 201, category_response.get_json())
        category_id = category_response.get_json()["id"]

        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/health").get_json()["status"], "healthy")
        self.assertEqual(self.client.get("/tasks").status_code, 200)
        self.assertEqual(self.client.get("/tasks/search").status_code, 200)
        self.assertEqual(self.client.get("/tasks/stats").status_code, 200)
        self.assertEqual(self.client.get("/users").status_code, 200)
        self.assertEqual(self.client.get(f"/users/{user_id}").status_code, 200)
        self.assertEqual(self.client.get(f"/users/{user_id}/tasks").status_code, 200)
        self.assertEqual(self.client.get("/categories").status_code, 200)
        self.assertEqual(self.client.get("/reports/summary").status_code, 200)
        self.assertEqual(self.client.get(f"/reports/user/{user_id}").status_code, 200)

        login = self.client.post(
            "/login", json={"email": "person@example.test", "password": "test-password"}
        )
        self.assertEqual(login.status_code, 200, login.get_json())
        self.assertNotIn("token", login.get_json())

        task_response = self.client.post(
            "/tasks", json={"title": "Route smoke task", "user_id": user_id, "category_id": category_id}
        )
        self.assertEqual(task_response.status_code, 201, task_response.get_json())
        task_id = task_response.get_json()["id"]
        self.assertEqual(self.client.get(f"/tasks/{task_id}").status_code, 200)
        update_task = self.client.put(f"/tasks/{task_id}", json={"title": "Updated route smoke task"})
        self.assertEqual(update_task.status_code, 200, update_task.get_json())
        self.assertEqual(update_task.get_json()["title"], "Updated route smoke task")

        update_user = self.client.put(f"/users/{user_id}", json={"name": "Updated Test Person"})
        self.assertEqual(update_user.status_code, 200, update_user.get_json())
        self.assertEqual(update_user.get_json()["name"], "Updated Test Person")
        update_category = self.client.put(
            f"/categories/{category_id}", json={"name": "Updated Route smoke"}
        )
        self.assertEqual(update_category.status_code, 200, update_category.get_json())
        self.assertEqual(update_category.get_json()["name"], "Updated Route smoke")

        # Exercise DELETE contracts only with IDs guaranteed not to exist.
        missing_id = 2_147_483_647
        self.assertEqual(self.client.delete(f"/tasks/{missing_id}").status_code, 404)
        self.assertEqual(self.client.delete(f"/users/{missing_id}").status_code, 404)
        self.assertEqual(self.client.delete(f"/categories/{missing_id}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
