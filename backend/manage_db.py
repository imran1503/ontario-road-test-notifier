"""Check or migrate the configured PostgreSQL database without printing secrets."""

import argparse
import os
import subprocess
import sys

from backend import server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "migrate", "test"))
    args = parser.parse_args()
    server.load_dot_env()
    if not server.postgres_enabled() or not os.getenv("DATABASE_URL"):
        parser.error("Set DATABASE_URL to a PostgreSQL URL first.")
    try:
        if args.command == "check":
            with server.get_db() as db:
                db.execute("SELECT 1 AS ok").fetchone()
            print("PostgreSQL connection successful.")
        elif args.command == "migrate":
            server.init_db()
            print("PostgreSQL migrations applied.")
        else:
            env = {**os.environ, "TEST_DATABASE_URL": os.environ["DATABASE_URL"]}
            return subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_postgres.py", "-v"],
                env=env,
                check=False,
            ).returncode
    except RuntimeError as error:
        print(f"PostgreSQL operation failed. {error}", file=sys.stderr)
        return 1
    except Exception as error:
        # Report a diagnostic code without printing connection details or data.
        sqlstate = getattr(error, "sqlstate", None)
        detail = f", SQLSTATE {sqlstate}" if sqlstate else ""
        print(f"PostgreSQL operation failed ({type(error).__name__}{detail}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
