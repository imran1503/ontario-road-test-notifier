"""Opt-in PostgreSQL integration tests using an isolated temporary schema."""

import json
import os
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from backend import server as app


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL is not configured")
class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg import sql

        url = os.environ["TEST_DATABASE_URL"]
        real_connect = psycopg.connect
        schema = "road_test_ci_" + uuid.uuid4().hex
        identifier = sql.Identifier(schema)

        try:
            with real_connect(url, autocommit=True, connect_timeout=15) as connection:
                connection.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        except psycopg.Error:
            raise RuntimeError("Could not create an isolated PostgreSQL test schema.") from None

        def remove_schema():
            with real_connect(url, autocommit=True, connect_timeout=15) as connection:
                connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))

        cls.addClassCleanup(remove_schema)

        def connect_to_test_schema(*args, **kwargs):
            connection = real_connect(*args, **kwargs)
            connection.execute(sql.SQL("SET search_path TO {}").format(identifier))
            return connection

        env_patch = patch.dict(os.environ, {"DATABASE_URL": url, "ROAD_TEST_DB_MODE": "postgres"})
        env_patch.start()
        cls.addClassCleanup(env_patch.stop)
        connect_patch = patch.object(psycopg, "connect", side_effect=connect_to_test_schema)
        connect_patch.start()
        cls.addClassCleanup(connect_patch.stop)
        app.init_db()
        app.init_db()

    def test_account_scan_and_migrations(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.ApiHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"

        def request(path, body, cookie=None):
            headers = {"Content-Type": "application/json"}
            if cookie:
                headers["Cookie"] = cookie
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers=headers)
            try:
                response = urllib.request.urlopen(req, timeout=20)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                return response.status, json.load(response), response.headers

        profile = {
            "name": "Postgres Test",
            "email": "postgres-test@example.test",
            "password": "Password123",
            "bookedDate": "2030-10-20",
            "locations": ["Barrie"],
            "licenseTypes": ["G"],
            "emailAlerts": True,
            "scanFrequencyMinutes": 120,
        }
        with patch.object(app, "send_email_verification_email", return_value=True):
            status, result, headers = request("/api/auth/register", profile)
            self.assertEqual(status, 201)
            self.assertFalse(result["user"]["emailVerified"])
            self.assertEqual(request("/api/auth/register", profile)[0], 409)

        user_id = result["user"]["id"]
        with app.get_db() as db:
            db.execute("UPDATE users SET email_verified=1 WHERE id=?", (user_id,))
            migrations = db.execute("SELECT version FROM schema_migrations").fetchall()
            self.assertEqual(len(migrations), 1)

        available = [{"location": "Barrie", "testType": "G", "date": "2030-09-22"}]
        with patch.object(app, "send_email", return_value=True) as send:
            self.assertEqual(app.scan_user(user_id, available)["new"], 1)
            self.assertEqual(app.scan_user(user_id, available)["new"], 0)
            send.assert_called_once()
        self.assertEqual(app.user_notifications(user_id)[0]["emailStatus"], "sent")
        self.assertEqual(request("/api/auth/login", {"email": profile["email"], "password": "Password123"})[0], 200)
