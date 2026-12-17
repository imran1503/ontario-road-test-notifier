"""PostgreSQL connections and versioned schema migrations for the API."""

import hashlib
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parent / "migrations" / "postgres"
MIGRATION_LOCK = 721904618


class PostgresIntegrityError(Exception):
    """A PostgreSQL constraint rejected a write."""


class PostgresConnection:
    """Run the application's parameterized SQL using psycopg."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, parameters=None):
        import psycopg

        try:
            if parameters is None:
                return self.connection.execute(statement)
            # Application SQL uses ? only for placeholders, never in literals.
            return self.connection.execute(statement.replace("?", "%s"), parameters)
        except psycopg.IntegrityError as error:
            raise PostgresIntegrityError("Database constraint failed.") from error

    def execute_script(self, statement):
        self.connection.execute(statement, prepare=False)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def connect_postgres(url):
    if not url.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("DATABASE_URL must be a PostgreSQL connection URL.")
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        raise RuntimeError("Install the Python dependencies from requirements.txt.") from None

    try:
        connection = psycopg.connect(url, row_factory=dict_row, connect_timeout=15)
    except psycopg.Error:
        # Connection errors can contain credentials. Keep them out of logs.
        raise RuntimeError("Could not connect to PostgreSQL. Check DATABASE_URL and network access.") from None
    return PostgresConnection(connection)


def migrate_postgres(db):
    """Apply each migration once, in the caller's transaction."""
    db.execute("SELECT pg_advisory_xact_lock(?)", (MIGRATION_LOCK,))
    db.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    applied = {row["version"]: row["checksum"] for row in db.execute("SELECT version, checksum FROM schema_migrations")}
    for path in sorted(MIGRATIONS.glob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        if path.name in applied:
            if applied[path.name] != checksum:
                raise RuntimeError(f"Applied migration {path.name} has changed.")
            continue
        db.execute_script(sql)
        db.execute("INSERT INTO schema_migrations(version, checksum) VALUES(?, ?)", (path.name, checksum))
