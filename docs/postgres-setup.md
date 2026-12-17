# PostgreSQL setup with Neon

The API uses PostgreSQL when `DATABASE_URL` is set. For local development without it, the API uses SQLite in `backend/data/`.

## Configure the development database

1. Open the [Neon Console](https://console.neon.tech/) and select the project and development branch.
2. Select **Connect** and copy the connection string with TLS enabled.
3. Add it as `DATABASE_URL` in the repository root `.env` file. Preserve the other settings and keep the file out of Git.
4. Install the Python dependencies and check the connection from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.manage_db check
```

Confirm the URL points to the intended development branch before applying migrations.

```powershell
.\.venv\Scripts\python.exe -m backend.manage_db migrate
```

The API also applies pending migrations at startup. To run the optional PostgreSQL integration test against the configured database, use the command below. It creates and removes an isolated temporary schema.

```powershell
.\.venv\Scripts\python.exe -m backend.manage_db test
```

## Production

- Use a separate, clean production branch. Keep local test accounts and shared passwords out of it.
- Store the production connection string in the host's server-side environment as `DATABASE_URL`.
- Set `ROAD_TEST_DB_MODE=postgres` to prevent fallback to SQLite.
- Apply migrations to the intended branch and verify backup and recovery.
- Monitor Neon storage and compute usage.

See [Neon project documentation](https://neon.com/docs/manage/projects) and [connection guidance](https://neon.com/docs/get-started/connect-neon).
