# PostgreSQL setup with Neon Free

This sets up the hosted database for Road Test Alert. The API uses PostgreSQL when `DATABASE_URL` is configured and otherwise defaults to local SQLite.

## Option A — Create it in the Neon Console

1. Open [Neon Console](https://console.neon.tech/) and sign up or sign in. Use an account you control.
2. Choose **New Project**. Name it `road-test-alert` and select the **Free** plan if prompted. Choose a region near the future API host. If hosting is undecided, choose a nearby North American region.
3. Leave Postgres enabled. The default database name `neondb` is fine. Create the project. Other Neon services are unnecessary for this app.
4. In the project, create a development branch named `dev` from the empty default branch. Leave the default branch for production. Use `dev` for local testing and migrations during development.
5. Select **Connect**, choose the `dev` branch, and copy its connection string. Keep TLS enabled as supplied by Neon. Use the direct connection for migrations. A pooled connection can be used for the application when needed.
6. In the repository root, open the existing `.env` in your local editor. Add or update `DATABASE_URL` with the copied development connection string. Preserve all other settings. The file is ignored by Git. Never paste the URL into chat or commit it.
7. Optionally verify the branch in Neon’s SQL Editor with `SELECT current_database(), current_user;`. This confirms the database and role are reachable without changing data.

Install the Python dependencies and check the connection from the repository root in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m demo.manage_db check
```

If the check succeeds, apply migrations to the selected branch. Confirm that `DATABASE_URL` points to **Dev** before running this command.

```powershell
.\.venv\Scripts\python.exe -m demo.manage_db migrate
```

The API also applies pending migrations at startup. To run the opt-in PostgreSQL integration test against the development database, use the command below. It creates and removes an isolated temporary schema on that database.

```powershell
.\.venv\Scripts\python.exe -m demo.manage_db test
```

## Option B — Have the agent create the project

Ask me to create a **claimable Neon project** for Road Test Alert. Neon supports temporary agent provisioning with project-scoped credentials. Unclaimed projects expire after 72 hours, so you must open the claim link and transfer the project to your Neon organization within that window. You will sign in and complete the claim yourself. No payment details are required for the temporary project.

After claiming, confirm the project appears in your Neon organization and remains on Free. We can then create a separate development branch and connect the app. Keep the claim link private and never send database passwords or API keys in chat.

## Before public launch

- Use a clean production branch. Do not import the local test accounts or their shared password.
- Store the production connection string in the hosting provider’s server-side secrets as `DATABASE_URL`.
- Set `ROAD_TEST_DB_MODE=postgres` on the host so the API fails if the connection URL is missing.
- Run versioned migrations against the intended branch and test backup and recovery.
- Monitor Free plan storage and compute usage. Upgrade only when limits or reliability requirements warrant it.

References: [Manage projects](https://neon.com/docs/manage/projects), [Connect Neon to your stack](https://neon.com/docs/get-started/connect-neon), [Claimable Neon](https://neon.com/claimable-neon), [Plan limits](https://neon.com/docs/introduction/plans).
