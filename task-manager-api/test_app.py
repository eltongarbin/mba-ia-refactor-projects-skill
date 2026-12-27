"""Security and regression tests using only an in-memory SQLite database."""

import hashlib
import sqlite3
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app import create_app
from database import db
from models.auth_token import AuthToken
from models.task import Task
from models.user import User
from services.auth_service import token_digest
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
                "AUTH_TOKEN_TTL_SECONDS": 60,
            }
        )
        self.context = self.app.app_context()
        self.context.push()
        self.schema_empty_before_initialization = not inspect(db.engine).get_table_names()
        db.create_all()
        self.client = self.app.test_client()
        self.actor = None

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    @staticmethod
    def headers_for(user):
        return {"Authorization": f"Bearer {user['token']}"}

    def create_user(self, email="person@example.test", password="test-password"):
        response = self.client.post(
            "/users",
            json={"name": "Test Person", "email": email, "password": password},
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        user = response.get_json()
        login = self.client.post("/login", json={"email": email, "password": password})
        self.assertEqual(login.status_code, 200, login.get_json())
        user["token"] = login.get_json()["token"]
        self.actor = user
        return user

    def create_account(self, email, role, active=True, password="test-password"):
        user = User(name=role.title(), email=email, role=role, active=active)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login = self.client.post("/login", json={"email": email, "password": password})
        self.assertEqual(login.status_code, 200, login.get_json())
        return {**user.to_dict(), "token": login.get_json()["token"]}

    def create_admin(self, email="admin@example.test"):
        return self.create_account(email, "admin")

    def create_task(self, title, user_id=None, category_id=None, actor=None, **extra):
        body = {"title": title, "user_id": user_id, "category_id": category_id}
        body.update(extra)
        principal = actor or self.actor
        headers = self.headers_for(principal) if principal else None
        response = self.client.post("/tasks", json=body, headers=headers)
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def create_category(self, name, actor=None):
        admin = actor or self.create_admin()
        response = self.client.post(
            "/categories", json={"name": name}, headers=self.headers_for(admin)
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    @staticmethod
    def integrity_error(message):
        return IntegrityError(
            "simulated insert/update",
            {},
            sqlite3.IntegrityError(message),
        )

    def test_user_email_prechecks_and_update_contract(self):
        first = self.create_user("first@example.test")
        second = self.create_user("second@example.test")

        duplicate_create = self.client.post(
            "/users",
            json={
                "name": "Duplicate",
                "email": "second@example.test",
                "password": "test-password",
            },
        )
        self.assertEqual(duplicate_create.status_code, 409)
        self.assertEqual(duplicate_create.get_json(), {"error": "Email já cadastrado"})

        admin = self.create_admin()
        duplicate_update = self.client.put(
            f"/users/{first['id']}",
            json={"email": "second@example.test"},
            headers=self.headers_for(admin),
        )
        self.assertEqual(duplicate_update.status_code, 409)
        self.assertEqual(duplicate_update.get_json(), {"error": "Email já cadastrado"})

        same_email_update = self.client.put(
            f"/users/{first['id']}",
            json={"email": "first@example.test"},
            headers=self.headers_for(admin),
        )
        self.assertEqual(same_email_update.status_code, 200, same_email_update.get_json())
        self.assertEqual(same_email_update.get_json()["email"], "first@example.test")
        self.assertNotIn("password", same_email_update.get_json())

        unique_email_update = self.client.put(
            f"/users/{first['id']}",
            json={"email": "renamed@example.test"},
            headers=self.headers_for(admin),
        )
        self.assertEqual(unique_email_update.status_code, 200, unique_email_update.get_json())
        self.assertEqual(unique_email_update.get_json()["email"], "renamed@example.test")

    def test_duplicate_email_commit_races_return_existing_conflict_contract(self):
        admin = self.create_admin()
        target = self.create_user("target@example.test")
        original_commit = OrmSession.commit
        racing_emails = iter(
            ("create-race@example.test", "update-race@example.test")
        )

        def commit_after_competing_insert(session):
            email = next(racing_emails)
            new_user = next(
                (item for item in session.new if isinstance(item, User)),
                None,
            )
            if new_user is not None:
                primary_user = new_user
            else:
                primary_user = next(
                    item
                    for item in session.dirty
                    if isinstance(item, User) and item.email == email
                )

            # End the request's pre-check transaction, then let an independent
            # SQLite session win the unique-email insert before the request commits.
            session.rollback()
            competing_user = User(name="Competing User", email=email)
            competing_user.set_password("test-password")
            with OrmSession(bind=db.engine) as competing_session:
                competing_session.add(competing_user)
                original_commit(competing_session)

            if new_user is not None:
                session.add(primary_user)
            else:
                primary_user.email = email
            return original_commit(session)

        with patch(
            "sqlalchemy.orm.Session.commit",
            autospec=True,
            side_effect=commit_after_competing_insert,
        ):
            create_response = self.client.post(
                "/users",
                json={
                    "name": "Racing Create",
                    "email": "create-race@example.test",
                    "password": "test-password",
                },
            )
            update_response = self.client.put(
                f"/users/{target['id']}",
                json={"email": "update-race@example.test"},
                headers=self.headers_for(admin),
            )

        for response in (create_response, update_response):
            self.assertEqual(response.status_code, 409, response.get_json())
            self.assertEqual(response.get_json(), {"error": "Email já cadastrado"})
        self.assertIsNotNone(User.query.filter_by(email="create-race@example.test").first())
        self.assertIsNotNone(User.query.filter_by(email="update-race@example.test").first())
        self.assertEqual(
            User.query.filter_by(id=target["id"]).one().email,
            "target@example.test",
        )

    def test_unrelated_integrity_errors_remain_generic_and_roll_back(self):
        create_error = self.integrity_error("NOT NULL constraint failed: users.name")
        with patch("sqlalchemy.orm.Session.commit", side_effect=create_error):
            create_response = self.client.post(
                "/users",
                json={
                    "name": "Generic Failure",
                    "email": "generic-create@example.test",
                    "password": "test-password",
                },
            )
        self.assertEqual(create_response.status_code, 500)
        self.assertEqual(create_response.get_json(), {"error": "Erro ao criar usuário"})
        self.assertIsNone(User.query.filter_by(email="generic-create@example.test").first())

        target = self.create_user("generic-update@example.test")
        update_error = self.integrity_error(
            "UNIQUE constraint failed: auth_tokens.token_digest"
        )
        admin = self.create_admin()
        with patch("sqlalchemy.orm.Session.commit", side_effect=update_error):
            update_response = self.client.put(
                f"/users/{target['id']}",
                json={"name": "Should Roll Back"},
                headers=self.headers_for(admin),
            )
        self.assertEqual(update_response.status_code, 500)
        self.assertEqual(update_response.get_json(), {"error": "Erro ao atualizar"})
        self.assertEqual(
            User.query.filter_by(id=target["id"]).one().name,
            "Test Person",
        )

    def test_factory_does_not_create_schema_until_explicit_initialization(self):
        self.assertTrue(self.schema_empty_before_initialization)
        self.assertTrue(inspect(db.engine).get_table_names())
        self.assertIn("auth_tokens", inspect(db.engine).get_table_names())

    def test_password_policy_applies_to_creation_and_password_updates(self):
        short_password = "x" * 11
        minimum_password = "x" * 12
        rejected = self.client.post(
            "/users",
            json={"name": "Short Password", "email": "short@example.test", "password": short_password},
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.get_json(), {"error": "Senha deve ter no mínimo 12 caracteres"})

        created = self.client.post(
            "/users",
            json={"name": "Minimum Password", "email": "minimum@example.test", "password": minimum_password},
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        user_id = created.get_json()["id"]
        self.assertEqual(
            self.client.post(
                "/login", json={"email": "minimum@example.test", "password": minimum_password}
            ).status_code,
            200,
        )

        admin = self.create_admin()
        admin_headers = self.headers_for(admin)
        rejected_update = self.client.put(
            f"/users/{user_id}",
            json={"password": short_password},
            headers=admin_headers,
        )
        self.assertEqual(rejected_update.status_code, 400)
        account = db.session.get(User, user_id)
        self.assertTrue(account.check_password(minimum_password))

        replacement_password = "y" * 12
        accepted_update = self.client.put(
            f"/users/{user_id}",
            json={"password": replacement_password},
            headers=admin_headers,
        )
        self.assertEqual(accepted_update.status_code, 200, accepted_update.get_json())
        self.assertNotIn("password", accepted_update.get_json())
        self.assertEqual(
            self.client.post(
                "/login", json={"email": "minimum@example.test", "password": minimum_password}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/login", json={"email": "minimum@example.test", "password": replacement_password}
            ).status_code,
            200,
        )

    def test_password_hashing_serialization_and_opaque_token_storage(self):
        user = self.create_user()
        account = User.query.filter_by(email="person@example.test").one()
        self.assertNotEqual(account.password, "test-password")
        self.assertTrue(account.check_password("test-password"))
        self.assertFalse(account.password_needs_rehash())
        self.assertNotIn("password", account.to_dict())
        self.assertNotIn("password", user)
        self.assertTrue(user["token"])

        record = AuthToken.query.filter_by(token_digest=token_digest(user["token"])).one()
        self.assertNotEqual(record.token_digest, user["token"])
        self.assertEqual(record.user_id, user["id"])
        self.assertIsNotNone(record.created_at)
        self.assertGreater(record.expires_at, record.created_at)
        self.assertFalse(hasattr(record, "token"))
        self.assertFalse(hasattr(record, "raw_token"))

        self.assertEqual(
            self.client.get(f"/users/{user['id']}", headers=self.headers_for(user)).status_code,
            200,
        )
        self.assertEqual(self.client.get("/users", headers=self.headers_for(user)).status_code, 403)

    def test_health_registration_and_login_are_public_but_other_routes_are_not(self):
        self.assertEqual(self.client.get("/health").get_json()["status"], "healthy")
        registered = self.client.post(
            "/users", json={"name": "Public", "email": "public@example.test", "password": "public-password"}
        )
        self.assertEqual(registered.status_code, 201)
        login = self.client.post(
            "/login", json={"email": "public@example.test", "password": "public-password"}
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn("token", login.get_json())
        self.assertEqual(login.get_json()["token_type"], "Bearer")

        protected = (
            ("GET", "/"),
            ("GET", "/tasks"),
            ("POST", "/tasks"),
            ("GET", "/tasks/1"),
            ("PUT", "/tasks/1"),
            ("DELETE", "/tasks/1"),
            ("GET", "/tasks/search"),
            ("GET", "/tasks/stats"),
            ("GET", "/users"),
            ("GET", "/users/1"),
            ("PUT", "/users/1"),
            ("DELETE", "/users/1"),
            ("GET", "/users/1/tasks"),
            ("POST", "/logout"),
            ("GET", "/reports/summary"),
            ("GET", "/reports/user/1"),
            ("GET", "/categories"),
            ("POST", "/categories"),
            ("PUT", "/categories/1"),
            ("DELETE", "/categories/1"),
        )
        for method, path in protected:
            with self.subTest(method=method, path=path):
                response = self.client.open(path, method=method, json={})
                self.assertEqual(response.status_code, 401, response.get_json())

    def test_invalid_expired_and_revoked_tokens_are_rejected(self):
        user = self.create_user()
        self.assertEqual(
            self.client.get("/tasks", headers={"Authorization": "Bearer not-a-token"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/tasks", headers={"Authorization": f"Basic {user['token']}"}).status_code,
            401,
        )

        old_token = user["token"]
        row = AuthToken.query.filter_by(token_digest=token_digest(old_token)).one()
        row.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()
        self.assertEqual(self.client.get("/tasks", headers=self.headers_for(user)).status_code, 401)

        fresh = self.client.post(
            "/login", json={"email": "person@example.test", "password": "test-password"}
        ).get_json()["token"]
        user["token"] = fresh
        logout = self.client.post("/logout", headers=self.headers_for(user))
        self.assertEqual(logout.status_code, 200)
        self.assertIsNotNone(
            AuthToken.query.filter_by(token_digest=token_digest(fresh)).one().revoked_at
        )
        self.assertEqual(self.client.get("/tasks", headers=self.headers_for(user)).status_code, 401)

    def test_inactive_account_and_current_role_are_checked_on_each_request(self):
        manager = self.create_account("manager@example.test", "manager")
        manager_headers = self.headers_for(manager)
        self.assertEqual(self.client.get("/reports/summary", headers=manager_headers).status_code, 403)
        self.assertEqual(self.client.get("/categories", headers=manager_headers).status_code, 403)
        self.assertEqual(self.client.get("/users", headers=manager_headers).status_code, 403)

        account = db.session.get(User, manager["id"])
        account.role = "admin"
        db.session.commit()
        self.assertEqual(self.client.get("/reports/summary", headers=manager_headers).status_code, 200)
        account.role = "manager"
        account.active = False
        db.session.commit()
        self.assertEqual(self.client.get("/tasks", headers=manager_headers).status_code, 401)
        self.assertEqual(self.client.get("/reports/summary", headers=manager_headers).status_code, 401)
        inactive_login = self.client.post(
            "/login", json={"email": "manager@example.test", "password": "test-password"}
        )
        self.assertEqual(inactive_login.status_code, 401)

    def test_public_registration_cannot_assign_privileges_and_user_management_is_admin_only(self):
        rejected = self.client.post(
            "/users",
            json={"name": "Admin Attempt", "email": "admin-attempt@example.test", "password": "test-password", "role": "admin"},
        )
        self.assertEqual(rejected.status_code, 403)
        user = self.create_user()
        self.assertEqual(user["role"], "user")
        headers = self.headers_for(user)

        for payload in ({"active": False}, {"role": "admin"}, {"password": "other-password"}):
            response = self.client.put(f"/users/{user['id']}", json=payload, headers=headers)
            self.assertEqual(response.status_code, 403)
        account = db.session.get(User, user["id"])
        self.assertEqual(account.role, "user")
        self.assertTrue(account.active)
        self.assertTrue(account.check_password("test-password"))

        admin = self.create_admin()
        update = self.client.put(
            f"/users/{user['id']}", json={"role": "manager"}, headers=self.headers_for(admin)
        )
        self.assertEqual(update.status_code, 200, update.get_json())
        self.assertEqual(update.get_json()["role"], "manager")
        self.assertEqual(self.client.get("/tasks", headers=headers).status_code, 401)

    def test_legacy_md5_is_rehashed_only_after_successful_login(self):
        legacy_hash = hashlib.md5(b"legacy-pass").hexdigest()
        user = User(name="Legacy Person", email="legacy@example.test", password=legacy_hash)
        db.session.add(user)
        db.session.commit()

        wrong = self.client.post(
            "/login", json={"email": "legacy@example.test", "password": "wrong-pass"}
        )
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(user.password, legacy_hash)
        self.assertEqual(AuthToken.query.filter_by(user_id=user.id).count(), 0)

        response = self.client.post(
            "/login", json={"email": "legacy@example.test", "password": "legacy-pass"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("password", response.get_json()["user"])
        self.assertTrue(user.check_password("legacy-pass"))
        self.assertFalse(user.password_needs_rehash())
        self.assertNotEqual(user.password, legacy_hash)
        self.assertEqual(AuthToken.query.filter_by(user_id=user.id).count(), 1)

    def test_tasks_are_owner_scoped_and_user_id_cannot_widen_scope(self):
        owner_a = self.create_user("a@example.test")
        owner_b = self.create_user("b@example.test")
        task_b = self.create_task("B private", owner_id=owner_b["id"], actor=owner_b)
        self.create_task("A private", owner_id=owner_a["id"], actor=owner_a)
        forced_owner = self.create_task(
            "Cannot assign to B", user_id=owner_b["id"], actor=owner_a
        )
        self.assertEqual(forced_owner["user_id"], owner_a["id"])

        headers = self.headers_for(owner_a)
        updated = self.client.put(
            f"/tasks/{forced_owner['id']}",
            json={"title": "Still owned by A", "user_id": owner_b["id"]},
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200, updated.get_json())
        self.assertEqual(updated.get_json()["user_id"], owner_a["id"])

        tasks = self.client.get(
            f"/tasks?user_id={owner_b['id']}", headers=headers
        )
        self.assertEqual(tasks.status_code, 200)
        self.assertEqual(tasks.headers["X-Total-Count"], "2")
        self.assertTrue(all(item["user_id"] == owner_a["id"] for item in tasks.get_json()))
        search = self.client.get(
            f"/tasks/search?q=private&user_id={owner_b['id']}", headers=headers
        )
        self.assertEqual(search.headers["X-Total-Count"], "1")
        self.assertEqual(search.get_json()[0]["user_id"], owner_a["id"])

        self.assertEqual(self.client.get(f"/tasks/{task_b['id']}", headers=headers).status_code, 404)
        self.assertEqual(
            self.client.put(f"/tasks/{task_b['id']}", json={"title": "steal"}, headers=headers).status_code,
            404,
        )
        self.assertEqual(self.client.delete(f"/tasks/{task_b['id']}", headers=headers).status_code, 404)
        self.assertEqual(
            self.client.get(f"/users/{owner_b['id']}/tasks", headers=headers).status_code, 403
        )
        self.assertEqual(
            self.client.get(f"/reports/user/{owner_b['id']}", headers=headers).status_code, 403
        )

    def test_manager_is_not_admin_but_admin_has_global_task_and_report_access(self):
        owner_a = self.create_user("a@example.test")
        owner_b = self.create_user("b@example.test")
        self.create_task("A task", actor=owner_a)
        self.create_task("B task", actor=owner_b)
        manager = self.create_account("manager@example.test", "manager")
        manager_headers = self.headers_for(manager)
        self.assertEqual(self.client.get("/tasks", headers=manager_headers).headers["X-Total-Count"], "0")
        self.assertEqual(self.client.get("/reports/summary", headers=manager_headers).status_code, 403)

        admin = self.create_admin()
        admin_headers = self.headers_for(admin)
        self.assertEqual(self.client.get("/tasks", headers=admin_headers).headers["X-Total-Count"], "2")
        self.assertEqual(self.client.get("/reports/summary", headers=admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/users", headers=admin_headers).status_code, 200)
        nested_tasks = self.client.get(
            f"/users/{owner_a['id']}/tasks", headers=admin_headers
        )
        self.assertEqual(nested_tasks.status_code, 200)
        self.assertEqual(nested_tasks.headers["X-Total-Count"], "1")

    def test_collections_nested_tasks_categories_and_pagination(self):
        user = self.create_user()
        admin = self.create_admin()
        category = self.create_category("Planning", actor=admin)
        for index in range(3):
            self.create_task(f"Task {index}", user_id=user["id"], category_id=category["id"], actor=user)

        tasks = self.client.get("/tasks?limit=2&offset=1", headers=self.headers_for(user))
        self.assertEqual(tasks.status_code, 200)
        self.assertEqual(len(tasks.get_json()), 2)
        self.assertEqual(tasks.headers["X-Total-Count"], "3")

        users = self.client.get("/users?limit=1", headers=self.headers_for(admin))
        self.assertEqual(len(users.get_json()), 1)
        self.assertEqual(users.headers["X-Total-Count"], "2")

        categories = self.client.get("/categories?limit=1", headers=self.headers_for(admin))
        self.assertEqual(len(categories.get_json()), 1)
        self.assertEqual(categories.headers["X-Total-Count"], "1")

        detail = self.client.get(f"/users/{user['id']}?limit=1", headers=self.headers_for(user))
        self.assertEqual(len(detail.get_json()["tasks"]), 1)
        self.assertEqual(detail.get_json()["tasks_total"], 3)
        self.assertTrue(detail.get_json()["tasks_truncated"])
        own_tasks = self.client.get(f"/users/{user['id']}/tasks?limit=2", headers=self.headers_for(user))
        self.assertEqual(len(own_tasks.get_json()), 2)
        self.assertEqual(own_tasks.headers["X-Total-Count"], "3")

    def test_search_pagination_and_invalid_numeric_parameters(self):
        user = self.create_user()
        admin = self.create_admin()
        self.create_task("Findable task", actor=user)
        response = self.client.get("/tasks/search?q=Findable&limit=1", headers=self.headers_for(user))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()), 1)
        self.assertEqual(response.headers["X-Total-Count"], "1")

        for query in (
            "/tasks/search?priority=not-a-number",
            "/tasks?limit=5",
            "/tasks?offset=-1",
            "/tasks/search?user_id=0",
        ):
            with self.subTest(query=query):
                response = self.client.get(query, headers=self.headers_for(admin))
                self.assertEqual(response.status_code, 400)

    def test_categories_and_global_reports_are_admin_only(self):
        user = self.create_user()
        admin = self.create_admin()
        user_headers = self.headers_for(user)
        admin_headers = self.headers_for(admin)
        self.assertEqual(self.client.get("/categories", headers=user_headers).status_code, 403)
        self.assertEqual(self.client.post("/categories", json={"name": "Denied"}, headers=user_headers).status_code, 403)
        self.assertEqual(self.client.get("/reports/summary", headers=user_headers).status_code, 403)

        category = self.create_category("Planning", actor=admin)
        for payload in (None, "{invalid-json"):
            response = self.client.put(
                f"/categories/{category['id']}", data=payload, content_type="application/json", headers=admin_headers
            )
            self.assertEqual(response.status_code, 400)
        for payload in ({}, {"unknown": "ignored"}):
            response = self.client.put(f"/categories/{category['id']}", json=payload, headers=admin_headers)
            self.assertEqual(response.status_code, 400)
        response = self.client.put(f"/categories/{category['id']}", json={"name": "Updated"}, headers=admin_headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["name"], "Updated")

    def test_reports_aggregate_counts_and_personal_report_is_owner_only(self):
        user = self.create_user()
        other = self.create_user("other@example.test")
        admin = self.create_admin()
        category = self.create_category("Planning", actor=admin)
        self.create_task("Completed", user["id"], category["id"], actor=user, status="done", priority=1)
        self.create_task("Pending", user["id"], category["id"], actor=user, status="pending", priority=3)
        self.create_task("Other task", other["id"], category["id"], actor=other, status="pending")

        report = self.client.get("/reports/summary?limit=1", headers=self.headers_for(admin)).get_json()
        self.assertEqual(report["overview"]["total_tasks"], 3)
        self.assertEqual(report["tasks_by_status"]["done"], 1)
        self.assertEqual(len(report["user_productivity"]), 1)
        self.assertEqual(report["user_productivity"][0]["total_tasks"], 2)

        user_report = self.client.get(f"/reports/user/{user['id']}", headers=self.headers_for(user))
        self.assertEqual(user_report.status_code, 200)
        self.assertEqual(user_report.get_json()["statistics"]["total_tasks"], 2)
        self.assertEqual(user_report.get_json()["statistics"]["completion_rate"], 50.0)
        self.assertEqual(
            self.client.get(f"/reports/user/{user['id']}", headers=self.headers_for(other)).status_code,
            403,
        )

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

    def test_failed_task_write_rolls_back_in_memory_session(self):
        user = self.create_user()
        with patch("sqlalchemy.orm.Session.commit", side_effect=RuntimeError("forced rollback test")):
            response = self.client.post(
                "/tasks", json={"title": "Temporary task"}, headers=self.headers_for(user)
            )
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

    def test_all_route_method_pairs_remain_registered(self):
        registered = {
            (rule.rule, method)
            for rule in self.app.url_map.iter_rules()
            for method in rule.methods
            if method not in {"HEAD", "OPTIONS"}
        }
        expected = {
            ("/", "GET"), ("/health", "GET"),
            ("/tasks", "GET"), ("/tasks", "POST"),
            ("/tasks/<int:task_id>", "GET"), ("/tasks/<int:task_id>", "PUT"),
            ("/tasks/<int:task_id>", "DELETE"), ("/tasks/search", "GET"),
            ("/tasks/stats", "GET"), ("/users", "GET"), ("/users", "POST"),
            ("/users/<int:user_id>", "GET"), ("/users/<int:user_id>", "PUT"),
            ("/users/<int:user_id>", "DELETE"), ("/users/<int:user_id>/tasks", "GET"),
            ("/login", "POST"), ("/logout", "POST"),
            ("/reports/summary", "GET"), ("/reports/user/<int:user_id>", "GET"),
            ("/categories", "GET"), ("/categories", "POST"),
            ("/categories/<int:cat_id>", "PUT"), ("/categories/<int:cat_id>", "DELETE"),
        }
        self.assertEqual(len(expected), 23)
        self.assertTrue(expected.issubset(registered), expected - registered)

    def test_authenticated_route_smoke_with_synthetic_data(self):
        user = self.create_user()
        admin = self.create_admin()
        user_headers = self.headers_for(user)
        admin_headers = self.headers_for(admin)
        category_response = self.client.post(
            "/categories", json={"name": "Route smoke"}, headers=admin_headers
        )
        self.assertEqual(category_response.status_code, 201, category_response.get_json())
        category_id = category_response.get_json()["id"]
        user_id = user["id"]

        self.assertEqual(self.client.get("/", headers=user_headers).status_code, 200)
        self.assertEqual(self.client.get("/health").get_json()["status"], "healthy")
        self.assertEqual(self.client.get("/tasks", headers=user_headers).status_code, 200)
        self.assertEqual(self.client.get("/tasks/search", headers=user_headers).status_code, 200)
        self.assertEqual(self.client.get("/tasks/stats", headers=user_headers).status_code, 200)
        self.assertEqual(self.client.get("/users", headers=admin_headers).status_code, 200)
        self.assertEqual(self.client.get(f"/users/{user_id}", headers=user_headers).status_code, 200)
        self.assertEqual(self.client.get(f"/users/{user_id}/tasks", headers=user_headers).status_code, 200)
        self.assertEqual(self.client.get("/categories", headers=admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/reports/summary", headers=admin_headers).status_code, 200)
        self.assertEqual(self.client.get(f"/reports/user/{user_id}", headers=user_headers).status_code, 200)

        login = self.client.post("/login", json={"email": "person@example.test", "password": "test-password"})
        self.assertEqual(login.status_code, 200, login.get_json())
        self.assertIn("token", login.get_json())

        task_response = self.client.post(
            "/tasks", json={"title": "Route smoke task", "user_id": user_id, "category_id": category_id}, headers=user_headers
        )
        self.assertEqual(task_response.status_code, 201, task_response.get_json())
        task_id = task_response.get_json()["id"]
        self.assertEqual(self.client.get(f"/tasks/{task_id}", headers=user_headers).status_code, 200)
        update_task = self.client.put(
            f"/tasks/{task_id}", json={"title": "Updated route smoke task"}, headers=user_headers
        )
        self.assertEqual(update_task.status_code, 200, update_task.get_json())
        self.assertEqual(update_task.get_json()["title"], "Updated route smoke task")

        update_user = self.client.put(
            f"/users/{user_id}", json={"name": "Updated Test Person"}, headers=admin_headers
        )
        self.assertEqual(update_user.status_code, 200, update_user.get_json())
        self.assertEqual(update_user.get_json()["name"], "Updated Test Person")
        update_category = self.client.put(
            f"/categories/{category_id}", json={"name": "Updated Route smoke"}, headers=admin_headers
        )
        self.assertEqual(update_category.status_code, 200, update_category.get_json())

        missing_id = 2_147_483_647
        self.assertEqual(self.client.delete(f"/tasks/{missing_id}", headers=user_headers).status_code, 404)
        self.assertEqual(self.client.delete(f"/users/{missing_id}", headers=admin_headers).status_code, 404)
        self.assertEqual(self.client.delete(f"/categories/{missing_id}", headers=admin_headers).status_code, 404)


if __name__ == "__main__":
    unittest.main()
