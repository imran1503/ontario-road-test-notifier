# Ontario Road Test Notifier

An Ontario road test availability notifier with a GitHub Actions bot and a React account web app. It checks for earlier G and G2 appointments that match a driver's preferences and emails them when a match appears.

## Features

- **Automated Monitoring:** Runs hourly via GitHub Actions (can be customized).
- **API-Based:** Fetches data directly from the hidden JSON API used by the website (much faster and more reliable than HTML scraping).
- **Custom Filters:** Only alerts you for the specific cities and license types (G or G2) you care about.
- **Spam-Free:** Uses a deduplication system (`notified_dates.json`) so you only get an email when a *new* appointment appears, not every time the bot runs.
- **Beautiful Email Alerts:** Sends an HTML-formatted email through the configured SMTP server with a clean table of available dates.
- **Self-Updating:** Automatically commits the updated `notified_dates.json` file back to the repository so it never forgets what it has already emailed you about.

## How It Works

1. Every hour, GitHub Actions spins up a virtual machine.
2. The Python script (`check_dates.py`) fetches the latest available dates from the DriveTest statistics JSON.
3. It filters the results based on your `MY_LOCATIONS` and `MY_LICENSE_TYPES`.
4. If a new appointment is found (one that hasn't been emailed before), it sends you an alert through SMTP.
5. The bot saves a record of the alert to `notified_dates.json` and commits it to the repository to prevent spamming you on the next run.



## Road Test Alert web application

The web app is the intended way for drivers to use the notification service: people create an account, save their booked test and preferences, and receive email when an earlier matching appointment appears. Drivers still review availability and change their booking through the official [DriveTest booking site](https://booking.drivetest.ca/); Road Test Alert does not reserve or rebook appointments.

### How a driver uses it

1. Create an account with an email address, booked test date, G or G2 class, and one or more test centres. Confirm the email address from the link we send to enable automatic alerts.
2. On first sign-in, review “How it works.” The overview is the landing page on later visits.
3. Automatic checks use the interval selected in Account settings. A driver can also start a manual check from Overview.
4. Matching earlier dates appear in alert history and are emailed to the account address. The email and account overview link to DriveTest so the driver can check the opening and manage their appointment.
5. If the booked date, test filters, email address, or password change, update them on the single Account page. Future scans use the updated search settings. Changing the email address or password requires the current password.
6. If a password is forgotten, choose **Reset it** from the sign-in form. The reset link is sent by email and expires after one hour.

### Hosted service goal

The intended release is one hosted web app and API shared by its users. Drivers should be able to register and use the service without cloning this repository or starting a server on their own computer. Each account's profile and alert history must remain available across sessions and app restarts.

This repository contains the app and API in `demo/`; it is not yet a hosted public service. PostgreSQL support and migrations are available through `DATABASE_URL`. See the [PostgreSQL setup walkthrough](docs/postgres-setup.md). Before launch, deploy the React app and API, configure HTTPS and production secrets, set `APP_BASE_URL` to the public app URL, configure email, add operational monitoring, and ensure the scheduled scanner runs reliably. Do not use the local test accounts or their shared password in a public deployment.

### Run locally for development

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd demo\
npm install
npm run dev
```

The development launcher automatically uses the root `.venv` when available. Set `PYTHON` only to override that interpreter.

Open the Vite URL printed in the terminal (normally `http://127.0.0.1:5173`). The `dev` command starts the Python API on port 8766 before Vite. It requires Python 3 and Node.js. With `DATABASE_URL` configured, accounts and notifications are stored in PostgreSQL. Without it, local data is stored in the ignored SQLite database at `demo/data/road_test_alerts.sqlite3`.

### Email and local test accounts

Email delivery uses direct SMTP only. Credentials stay on the server and are never sent to the browser.

#### Configure the local `.env` file

1. From the repository root, edit the existing `.env` file. If one does not exist, copy `.env.example` to `.env`. Do not replace an existing `.env`; it may contain other local settings.
2. Set `SMTP_USERNAME` to `ontariodrivetestnotification@gmail.com` and `SMTP_PASSWORD` to an app password generated for that bot Gmail account. Do not put the app password in a terminal command or commit it to Git.
3. Set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `EMAIL_FROM_ADDRESS=ontariodrivetestnotification@gmail.com`, and `EMAIL_FROM_NAME=Ontario Road Test Alert Bot`.
4. Save `.env`, stop the running app, then restart it from `demo` with `npm run dev`. The command belongs in the terminal; SMTP settings belong only in `.env`.

Gmail app passwords require 2-Step Verification. Gmail's standard account sending limit still applies. See Google's [Gmail sending limits](https://support.google.com/mail/answer/22839) and [app password instructions](https://support.google.com/accounts/answer/185833).

Other transactional providers can use the same SMTP configuration if they supply SMTP credentials. For example, Resend currently offers 3,000 emails per month with a 100-per-day cap on its free plan, but requires a verified sending domain; SMTP2GO offers 1,000 per month and 200 per day and also requires a domain or verified sender. See their current [Resend pricing](https://resend.com/pricing) and [SMTP2GO free plan limits](https://support.smtp2go.com/hc/en-gb/articles/223087947-Free-Plan).

These accounts are seeded in the current local database for trying the app. They share the password `password`; all ten addresses route to `ontariodrivetestnotification@gmail.com`.

| Email | Booked test date |
|---|---|
| `ontariodrivetestnotification+test1@gmail.com` | February 28, 2027 |
| `ontariodrivetestnotification+test2@gmail.com` | April 1, 2027 |
| `ontariodrivetestnotification+test3@gmail.com` | April 9, 2027 |
| `ontariodrivetestnotification+test4@gmail.com` | May 16, 2027 |
| `ontariodrivetestnotification+test5@gmail.com` | May 17, 2027 |
| `ontariodrivetestnotification+test6@gmail.com` | June 30, 2027 |
| `ontariodrivetestnotification+test7@gmail.com` | July 24, 2027 |
| `ontariodrivetestnotification+test8@gmail.com` | August 15, 2027 |
| `ontariodrivetestnotification+test9@gmail.com` | September 19, 2027 |
| `ontariodrivetestnotification+test10@gmail.com` | November 5, 2027 |

The local test accounts are not recreated automatically if the SQLite database is deleted or reset.

## Tests

From `demo/`, run the React unit tests, Python checker/API tests, and isolated Playwright browser test with:

```powershell
npm install
npx playwright install chromium
npm run test:all
```

The end-to-end test launches its own API and Vite server, uses a temporary SQLite database and fixture availability feed, and leaves the app's local account data and SMTP configuration untouched. GitHub Actions runs these suites for pushes and pull requests.
