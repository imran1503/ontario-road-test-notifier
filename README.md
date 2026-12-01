# Ontario Road Test Notifier

A free, automated GitHub Action bot that monitors Ontario DriveTest centres for available road test appointments (G and G2). When a new slot opens up that matches your criteria, it sends you an email notification instantly.

## Features

- **Automated Monitoring:** Runs hourly via GitHub Actions (can be customized).
- **API-Based:** Fetches data directly from the hidden JSON API used by the website (much faster and more reliable than HTML scraping).
- **Custom Filters:** Only alerts you for the specific cities and license types (G or G2) you care about.
- **Spam-Free:** Uses a deduplication system (`notified_dates.json`) so you only get an email when a *new* appointment appears, not every time the bot runs.
- **Beautiful Email Alerts:** Sends an HTML-formatted email via EmailJS with a clean table of available dates.
- **Self-Updating:** Automatically commits the updated `notified_dates.json` file back to the repository so it never forgets what it has already emailed you about.

## How It Works

1. Every hour, GitHub Actions spins up a virtual machine.
2. The Python script (`check_dates.py`) fetches the latest available dates from the DriveTest statistics JSON.
3. It filters the results based on your `MY_LOCATIONS` and `MY_LICENSE_TYPES`.
4. If a new appointment is found (one that hasn't been emailed before), it uses EmailJS to send you an alert.
5. The bot saves a record of the alert to `notified_dates.json` and commits it to the repository to prevent spamming you on the next run.



## Road Test Alert web application

The React application and Python account API are in `demo/`. From the repository root in PowerShell, start both services with:

```powershell
cd demo\
npm install
npm run dev
```

Open the Vite URL printed in the terminal (normally `http://127.0.0.1:5173`). The `dev` command starts the Python API on port 8766 first, then Vite. It requires Python 3 and Node.js. Account preferences and notification records are stored in the ignored local database at `demo/data/road_test_alerts.sqlite3`.

Users can create accounts and sign in with email and password. Passwords are stored as PBKDF2 hashes, and sessions use HTTP-only cookies. Each account keeps its own booked date, test centres, test types, automatic email delivery, and alert history. The first account created with the same name and filters as the existing `check_dates.py` settings can import the legacy IDs in `notified_dates.json`.

New accounts see “How it works” on their first sign-in; later sign-ins open Overview. Existing accounts keep their current Overview landing page, and the process summary is available from “How it works” in the navigation.

### Local test accounts

These accounts are seeded in the local database for trying the app. Use the same password for each: `password`.

| Email | Booked test date |
|---|---|
| `test1@example.test` | February 28, 2027 |
| `test2@example.test` | April 1, 2027 |
| `test3@example.test` | April 9, 2027 |
| `test4@example.test` | May 16, 2027 |
| `test5@example.test` | May 17, 2027 |

These accounts exist in the current local database. They are not recreated automatically if that database is deleted or reset.

The app can run a live availability scan manually. While the API is running, every account is also checked hourly. A new matching opening is emailed automatically to the address on that account. Email delivery reuses the existing `check_dates.send_email` function, EmailJS service/template IDs, and server-side `EMAILJS_*` settings from the root `.env`; credentials are never sent to the browser. The EmailJS template should use the existing `user_email` parameter for its recipient field.

This app currently runs on the local machine where it is started. A public release would need a persistent hosted API/database and HTTPS configuration.

## Tests

From `demo/`, run the React unit tests, Python checker/API tests, and isolated Playwright browser test with:

```powershell
npm install
npx playwright install chromium
npm run test:all
```

The end-to-end test launches its own API and Vite server, uses a temporary SQLite database and fixture availability feed, and leaves the app's local account data and EmailJS configuration untouched. GitHub Actions runs these suites for pushes and pull requests.
