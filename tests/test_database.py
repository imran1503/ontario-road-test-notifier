"""Unit tests for database selection, transactions and PostgreSQL migrations."""

import hashlib
import os
import sqlite3
import sys
import tempfile
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import postgres, server


class FakePsycopgError(Exception):
    pass


class FakeIntegrityError(FakePsycopgError):
    pass


class PostgresUnitTests(unittest.TestCase):
    def setUp(self):
        driver = types.ModuleType("psycopg")
        driver.Error = FakePsycopgError
        driver.IntegrityError = FakeIntegrityError
        driver.connect = MagicMock()
        rows = types.ModuleType("psycopg.rows")
        rows.dict_row = object()
        self.driver = driver
        self.rows = rows
        self.modules = patch.dict(sys.modules, {"psycopg": driver, "psycopg.rows": rows})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_connect_uses_dict_rows_and_timeout(self):
        connection = postgres.connect_postgres("postgresql://example.invalid/test")
        self.driver.connect.assert_called_once_with(
            "postgresql://example.invalid/test", row_factory=self.rows.dict_row, connect_timeout=15
        )
        self.assertIs(connection.connection, self.driver.connect.return_value)

    def test_invalid_url_is_rejected_before_connecting(self):
        with self.assertRaisesRegex(RuntimeError, "PostgreSQL connection URL"):
            postgres.connect_postgres("sqlite:///local.db")
        self.driver.connect.assert_not_called()

    def test_connection_error_does_not_expose_credentials(self):
        self.driver.connect.side_effect = FakePsycopgError("password=secret")
        with self.assertRaises(RuntimeError) as error:
            postgres.connect_postgres("postgresql://user:secret@example.invalid/test")
        self.assertNotIn("secret", str(error.exception))

    def test_missing_driver_has_actionable_error(self):
        with patch.dict(sys.modules, {"psycopg": None}):
            with self.assertRaisesRegex(RuntimeError, "requirements.txt"):
                postgres.connect_postgres("postgresql://example.invalid/test")

    def test_execute_translates_only_parameterized_statements(self):
        raw = MagicMock()
        db = postgres.PostgresConnection(raw)
        result = db.execute("SELECT * FROM users WHERE id=? AND email=?", (7, "a@example.test"))
        self.assertIs(result, raw.execute.return_value)
        raw.execute.assert_called_once_with(
            "SELECT * FROM users WHERE id=%s AND email=%s", (7, "a@example.test")
        )
        db.execute("SELECT 1")
        raw.execute.assert_called_with("SELECT 1")

    def test_integrity_error_is_translated(self):
        raw = MagicMock()
        raw.execute.side_effect = FakeIntegrityError("duplicate")
        with self.assertRaises(postgres.PostgresIntegrityError) as error:
            postgres.PostgresConnection(raw).execute("INSERT INTO users(email) VALUES(?)", ("a",))
        self.assertIsInstance(error.exception.__cause__, FakeIntegrityError)

    def test_script_and_transaction_methods_delegate(self):
        raw = MagicMock()
        db = postgres.PostgresConnection(raw)
        db.execute_script("CREATE TABLE example (id INTEGER)")
        db.commit()
        db.rollback()
        db.close()
        raw.execute.assert_called_once_with("CREATE TABLE example (id INTEGER)", prepare=False)
        raw.commit.assert_called_once_with()
        raw.rollback.assert_called_once_with()
        raw.close.assert_called_once_with()


class MigrationUnitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.migrations = patch.object(postgres, "MIGRATIONS", self.directory)
        self.migrations.start()
        self.addCleanup(self.migrations.stop)
        self.sql = "CREATE TABLE example (id INTEGER);"
        (self.directory / "001_example.sql").write_text(self.sql, encoding="utf-8")
        self.checksum = hashlib.sha256(self.sql.encode("utf-8")).hexdigest()

    def database_with_applied(self, rows):
        db = MagicMock()
        db.execute.side_effect = lambda sql, *args: rows if sql.startswith("SELECT version") else None
        return db

    def test_new_migration_is_locked_applied_and_recorded(self):
        db = self.database_with_applied([])
        postgres.migrate_postgres(db)
        self.assertEqual(db.execute.call_args_list[0], call(
            "SELECT pg_advisory_xact_lock(?)", (postgres.MIGRATION_LOCK,)
        ))
        db.execute_script.assert_called_once_with(self.sql)
        db.execute.assert_any_call(
            "INSERT INTO schema_migrations(version, checksum) VALUES(?, ?)",
            ("001_example.sql", self.checksum),
        )

    def test_applied_migration_is_skipped(self):
        db = self.database_with_applied([{"version": "001_example.sql", "checksum": self.checksum}])
        postgres.migrate_postgres(db)
        db.execute_script.assert_not_called()

    def test_modified_applied_migration_is_rejected(self):
        db = self.database_with_applied([{"version": "001_example.sql", "checksum": "different"}])
        with self.assertRaisesRegex(RuntimeError, "has changed"):
            postgres.migrate_postgres(db)
        db.execute_script.assert_not_called()

    def test_migrations_run_in_filename_order(self):
        (self.directory / "002_second.sql").write_text("SELECT 2;", encoding="utf-8")
        db = self.database_with_applied([])
        postgres.migrate_postgres(db)
        self.assertEqual(db.execute_script.call_args_list, [call(self.sql), call("SELECT 2;")])


class DatabaseContextUnitTests(unittest.TestCase):
    def test_database_mode_selection(self):
        for env, expected in (
            ({}, False),
            ({"DATABASE_URL": "postgresql://example.invalid/test"}, True),
            ({"DATABASE_URL": "postgresql://example.invalid/test", "ROAD_TEST_DB_MODE": "sqlite"}, False),
            ({"ROAD_TEST_DB_MODE": "postgres"}, True),
        ):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                self.assertEqual(server.postgres_enabled(), expected)
        with patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "invalid"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ROAD_TEST_DB_MODE"):
                server.postgres_enabled()

    def test_postgres_commits_and_closes_on_success(self):
        connection = MagicMock()
        with patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "postgres", "DATABASE_URL": "postgresql://example.invalid/test"}):
            with patch.object(server, "connect_postgres", return_value=connection):
                with server.get_db() as db:
                    self.assertIs(db, connection)
        connection.commit.assert_called_once_with()
        connection.rollback.assert_not_called()
        connection.close.assert_called_once_with()

    def test_postgres_rolls_back_and_closes_on_error(self):
        connection = MagicMock()
        with patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "postgres", "DATABASE_URL": "postgresql://example.invalid/test"}):
            with patch.object(server, "connect_postgres", return_value=connection):
                with self.assertRaisesRegex(ValueError, "failed"):
                    with server.get_db():
                        raise ValueError("failed")
        connection.commit.assert_not_called()
        connection.rollback.assert_called_once_with()
        connection.close.assert_called_once_with()

    def test_init_db_delegates_to_postgres_migrations(self):
        connection = MagicMock()
        with patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "postgres"}):
            with patch.object(server, "connect_postgres", return_value=connection):
                with patch.object(server, "migrate_postgres") as migrate:
                    server.init_db()
        migrate.assert_called_once_with(connection)
        connection.commit.assert_called_once_with()
        connection.close.assert_called_once_with()

    def test_sqlite_rolls_back_without_touching_project_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            with patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "sqlite"}):
                with patch.object(server, "DATA_DIR", path), patch.object(server, "DB_FILE", path / "test.sqlite3"):
                    with server.get_db() as db:
                        db.execute("CREATE TABLE example (id INTEGER PRIMARY KEY)")
                    with self.assertRaises(ValueError):
                        with server.get_db() as db:
                            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                            db.execute("INSERT INTO example VALUES (1)")
                            raise ValueError("failed")
                    with closing(sqlite3.connect(path / "test.sqlite3")) as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM example").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
