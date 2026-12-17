# Ontario Road Test Alert

A web application that notifies drivers when an earlier G or G2 road test matches their preferences. Drivers manage their accounts and alert settings in the React app. Booking changes take place on the [DriveTest booking site](https://booking.drivetest.ca/).

## Repository layout

```text
backend/              Python API, PostgreSQL access and migrations
frontend/             React app, Vite configuration and browser tests
scanner/              Legacy single-profile checker and its saved alert history
tests/                Python unit and integration tests
docs/                 Setup and operations documentation
.github/workflows/    CI tests and legacy checker workflow
```

The API stores accounts and notifications in Neon PostgreSQL when `DATABASE_URL` is set. Local development can use SQLite in `backend/data/`. The API also contains a background scheduler. The existing GitHub Actions checker is a manual, single-profile legacy workflow. A multi-user scheduled Actions workflow remains a deployment task.

## Local development

From the repository root in PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm run dev
```

Open the Vite URL printed in the terminal, normally `http://127.0.0.1:5173`. The launcher starts the Python API on port 8766 and automatically uses the root `.venv` when present. Set `PYTHON` to override the interpreter.

Copy `.env.example` to `.env` only if `.env` does not already exist. Configure `DATABASE_URL` with the Neon development connection string and the Gmail SMTP settings in `.env`. Keep this file private and out of Git. Gmail SMTP uses port 587 and an app password for the sending account. See Google's [app password instructions](https://support.google.com/accounts/answer/185833).

See the [PostgreSQL setup guide](docs/postgres-setup.md) for database checks and migrations.

## Tests

```powershell
npm --prefix frontend ci
npm --prefix frontend exec -- playwright install chromium
npm run test:all
```

The suite runs React tests, Python tests and an isolated Playwright browser test. The browser test uses temporary SQLite data and a fixture feed. An optional PostgreSQL integration test runs when `TEST_DATABASE_URL` is set. GitHub Actions runs the suite on pushes and pull requests.

## Deployment checklist

- Configure a production Python service and serve the built frontend over HTTPS.
- Set `DATABASE_URL`, `ROAD_TEST_DB_MODE=postgres`, `APP_BASE_URL` and `APP_SECURE_COOKIE=1` on the server.
- Configure the existing Gmail SMTP credentials as server-side secrets.
- Use a clean Neon production branch and apply migrations before launch.
- Configure reliable multi-user scheduled scans and monitoring. Avoid running duplicate schedulers.
- Verify the availability data source is authorized and reliable before public launch.

Build the frontend with `npm run build`. The output is in `frontend/dist/`.
