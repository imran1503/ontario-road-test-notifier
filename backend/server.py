"""API for the Road Test Alert web app.

Passwords are PBKDF2 hashes and sessions are opaque random tokens stored as
SHA-256 hashes. PostgreSQL is used when DATABASE_URL is configured. Local
development can also use SQLite under backend/data.
"""

import ast
from contextlib import contextmanager
from email.message import EmailMessage
from email.utils import formataddr
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
APP_DIR = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from backend.postgres import PostgresIntegrityError, connect_postgres, migrate_postgres
DATA_DIR = Path(os.getenv("ROAD_TEST_DATA_DIR", APP_DIR / "data"))
DB_FILE = DATA_DIR / "road_test_alerts.sqlite3"
CHECKER_FILE = ROOT / "scanner" / "check_dates.py"
HISTORY_FILE = ROOT / "scanner" / "notified_dates.json"
FEED_URL = "https://www.roadtestnotify.ca/statistics_data/bookable_dates.json"
SESSION_COOKIE = "road_test_session"
SESSION_SECONDS = 60 * 60 * 24 * 30
PASSWORD_ITERATIONS = 600_000
SCAN_LOCK = threading.Lock()
SCAN_SCHEDULER_POLL_SECONDS = 60
SCAN_FREQUENCIES_MINUTES = (60, 120, 360, 720, 1440)


def load_dot_env():
    """Load only process settings, without printing or returning secret values."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def read_local_defaults():
    defaults = {"name": "", "locations": [], "license_types": ["G"], "booked_date": ""}
    try:
        tree = ast.parse(CHECKER_FILE.read_text(encoding="utf-8"))
        names = {"MY_NAME": "name", "MY_LOCATIONS": "locations", "MY_LICENSE_TYPES": "license_types", "MY_APPOINTMENT": "booked_date"}
        config = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in names:
                        config[names[target.id]] = ast.literal_eval(node.value)
        defaults.update(config)
        formats = ("%b %d %Y", "%B %d, %Y", "%Y-%m-%d")
        for fmt in formats:
            try:
                defaults["booked_date"] = datetime.strptime(defaults["booked_date"], fmt).date().isoformat()
                break
            except ValueError:
                continue
    except (OSError, SyntaxError, ValueError):
        pass
    return defaults


@contextmanager
def get_db():
    if postgres_enabled():
        connection = connect_postgres(os.environ.get("DATABASE_URL", ""))
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_FILE, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def postgres_enabled():
    mode = os.getenv("ROAD_TEST_DB_MODE", "").lower()
    if mode not in ("", "sqlite", "postgres"):
        raise RuntimeError("ROAD_TEST_DB_MODE must be sqlite or postgres.")
    return mode == "postgres" or (not mode and bool(os.getenv("DATABASE_URL")))


def init_db():
    if postgres_enabled():
        with get_db() as db:
            migrate_postgres(db)
        return

    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_salt BLOB NOT NULL,
            password_hash BLOB NOT NULL,
            booked_date TEXT NOT NULL,
            locations_json TEXT NOT NULL,
            license_types_json TEXT NOT NULL,
            email_alerts INTEGER NOT NULL DEFAULT 1,
            email_verified INTEGER NOT NULL DEFAULT 1,
            scan_frequency_minutes INTEGER NOT NULL DEFAULT 120,
            has_seen_intro INTEGER NOT NULL DEFAULT 0,
            last_scan_at TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS password_reset_user ON password_reset_tokens(user_id);
        CREATE TABLE IF NOT EXISTS email_verification_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS email_verification_user ON email_verification_tokens(user_id);
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            location TEXT NOT NULL,
            test_type TEXT NOT NULL,
            available_date TEXT NOT NULL,
            email_status TEXT NOT NULL,
            found_at TEXT,
            UNIQUE(user_id, location, test_type, available_date)
        );
        CREATE TABLE IF NOT EXISTS legacy_migration (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            user_id INTEGER NOT NULL REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS notifications_user_date ON notifications(user_id, available_date);
        """)
        user_columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
        if "email_verified" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1")
        if "scan_frequency_minutes" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN scan_frequency_minutes INTEGER NOT NULL DEFAULT 120")
        if "has_seen_intro" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN has_seen_intro INTEGER NOT NULL DEFAULT 0")
            db.execute("UPDATE users SET has_seen_intro=1")


def profile_from_row(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "bookedDate": row["booked_date"],
        "locations": json.loads(row["locations_json"]),
        "licenseTypes": json.loads(row["license_types_json"]),
        "emailAlerts": bool(row["email_alerts"]),
        "emailVerified": bool(row["email_verified"]),
        "scanFrequencyMinutes": row["scan_frequency_minutes"],
        "hasSeenIntro": bool(row["has_seen_intro"]),
        "lastScanAt": row["last_scan_at"],
    }


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return salt, derived


def parse_feed_date(value):
    if not value:
        return None
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def fetch_available_dates():
    fixture_file = os.getenv("ROAD_TEST_FEED_FILE")
    if fixture_file:
        payload = json.loads(Path(fixture_file).read_text(encoding="utf-8"))
        rows = []
        for row in payload.get("rows", []):
            available_date = parse_feed_date(row.get("availableDateLabel") or row.get("availableDate"))
            if not available_date:
                continue
            rows.append({"location": row.get("testCentre", ""), "testType": row.get("testType", ""), "date": available_date})
        return rows
    request = urllib.request.Request(
        FEED_URL,
        headers={"User-Agent": "OntarioRoadTestAlert/1.0 (+appointment availability checker)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    rows = []
    for row in payload.get("rows", []):
        available_date = parse_feed_date(row.get("availableDateLabel") or row.get("availableDate"))
        if not available_date:
            continue
        rows.append({
            "location": row.get("testCentre", ""),
            "testType": row.get("testType", ""),
            "date": available_date,
        })
    return rows


def email_credentials_present():
    return all(os.getenv(key) for key in ("SMTP_USERNAME", "SMTP_PASSWORD"))


def send_email(profile, matches):
    # Reuse the shared SMTP sender; keep the import lazy for checker-only dependencies.
    from scanner import check_dates

    check_dates.MY_NAME = profile["name"]
    existing_format = [{
        "location": item["location"],
        "test_type": item["testType"],
        "date": item["date"],
    } for item in matches]
    return check_dates.send_email(existing_format, recipient_email=profile["email"], user_name=profile["name"])


def send_password_reset_email(recipient_email, recipient_name, reset_link):
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    if not (smtp_username and smtp_password):
        return False

    sender_email = os.getenv("EMAIL_FROM_ADDRESS") or smtp_username
    sender_name = os.getenv("EMAIL_FROM_NAME", "Ontario Road Test Alert Bot")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    message = EmailMessage()
    message["Subject"] = "Reset your Road Test Alert password"
    message["From"] = formataddr((sender_name, sender_email))
    message["To"] = recipient_email
    message.set_content(
        f"Hello {recipient_name},\n\n"
        "Use this link to choose a new Road Test Alert password. It expires in one hour.\n\n"
        f"{reset_link}\n\n"
        "If you did not request a password reset, you can ignore this email."
    )
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(smtp_username, smtp_password)
            server.send_message(message)
        return True
    except Exception:
        return False


def send_email_verification_email(recipient_email, recipient_name, verification_link):
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    if not (smtp_username and smtp_password):
        return False

    sender_email = os.getenv("EMAIL_FROM_ADDRESS") or smtp_username
    sender_name = os.getenv("EMAIL_FROM_NAME", "Ontario Road Test Alert Bot")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    message = EmailMessage()
    message["Subject"] = "Verify your Road Test Alert email"
    message["From"] = formataddr((sender_name, sender_email))
    message["To"] = recipient_email
    message.set_content(
        f"Hello {recipient_name},\n\n"
        "Confirm this email address to enable automatic road test alerts. This link expires in 24 hours.\n\n"
        f"{verification_link}\n\n"
        "If you did not create a Road Test Alert account, you can ignore this email."
    )
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(smtp_username, smtp_password)
            server.send_message(message)
        return True
    except Exception:
        return False


def issue_email_verification(user_id, recipient_email, recipient_name):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    now = int(time.time())
    with get_db() as db:
        db.execute("DELETE FROM email_verification_tokens WHERE user_id=?", (user_id,))
        db.execute(
            "INSERT INTO email_verification_tokens(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
            (token_hash, user_id, now + 24 * 60 * 60, now),
        )
    base_url = os.getenv("APP_BASE_URL", "http://127.0.0.1:5173").rstrip("/")
    verification_link = f"{base_url}/#verify-email?token={token}"
    if send_email_verification_email(recipient_email, recipient_name, verification_link):
        return True
    with get_db() as db:
        db.execute("DELETE FROM email_verification_tokens WHERE token_hash=?", (token_hash,))
    return False


def get_matches(profile, available):
    booked_date = date.fromisoformat(profile["bookedDate"])
    locations = set(profile["locations"])
    license_types = set(profile["licenseTypes"])
    unique = {}
    for item in available:
        if item["location"] not in locations or item["testType"] not in license_types:
            continue
        if date.fromisoformat(item["date"]) > booked_date:
            continue
        key = (item["location"], item["testType"], item["date"])
        unique[key] = item
    return sorted(unique.values(), key=lambda item: (item["date"], item["location"]))


def scan_user(user_id, available=None):
    with SCAN_LOCK:
        if available is None:
            available = fetch_available_dates()
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if not user:
                raise ValueError("Account not found.")
            profile = profile_from_row(user)
            matches = get_matches(profile, available)
            scan_time = datetime.now(timezone.utc).isoformat()
            db.execute("UPDATE users SET last_scan_at=? WHERE id=?", (scan_time, user_id))
            existing_rows = db.execute(
                "SELECT location, test_type, available_date, email_status FROM notifications WHERE user_id=?",
                (user_id,),
            ).fetchall()
            existing = {(r["location"], r["test_type"], r["available_date"]): r["email_status"] for r in existing_rows}
            new_items = [item for item in matches if existing.get((item["location"], item["testType"], item["date"])) not in ("sent", "recorded")]
            delivery_status = "off"
            email_error = None
            if profile["emailAlerts"] and profile["emailVerified"] and new_items:
                try:
                    delivery_status = "sent" if send_email(profile, new_items) else "failed"
                    if delivery_status == "failed":
                        email_error = "Email delivery failed. Check the server SMTP settings."
                except Exception:
                    delivery_status = "failed"
                    email_error = "Email delivery failed. Check the server SMTP settings and recipient address."
            elif profile["emailAlerts"] and profile["emailVerified"]:
                delivery_status = "sent"
            for item in matches:
                key = (item["location"], item["testType"], item["date"])
                status = existing.get(key)
                if status in ("sent", "recorded"):
                    continue
                if not profile["emailAlerts"]:
                    record_status = "recorded"
                elif not profile["emailVerified"]:
                    record_status = "pending_verification"
                else:
                    record_status = delivery_status
                db.execute(
                    "INSERT INTO notifications(user_id,location,test_type,available_date,email_status,found_at) "
                    "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,location,test_type,available_date) "
                    "DO UPDATE SET email_status=excluded.email_status, found_at=excluded.found_at",
                    (user_id, item["location"], item["testType"], item["date"], record_status, datetime.now(timezone.utc).isoformat()),
                )
            return {
                "checked": len(available),
                "matching": len(matches),
                "new": len(new_items),
                "emailStatus": delivery_status if new_items else "none",
                "emailError": email_error,
                "matches": matches,
                "scannedAt": scan_time,
            }


def user_notifications(user_id):
    with get_db() as db:
        rows = db.execute(
            "SELECT location,test_type,available_date,email_status,found_at FROM notifications WHERE user_id=? ORDER BY available_date ASC, (found_at IS NULL) ASC, found_at ASC, location",
            (user_id,),
        ).fetchall()
    return [{
        "location": r["location"],
        "testType": r["test_type"],
        "date": r["available_date"],
        "emailStatus": r["email_status"],
        "foundAt": r["found_at"],
    } for r in rows]


def import_legacy_history_if_matching(db, user_id, profile):
    if postgres_enabled():
        # The repository's legacy history belongs to local development only.
        return
    defaults = read_local_defaults()
    same_profile = (
        profile["name"] == defaults["name"]
        and profile["bookedDate"] == defaults["booked_date"]
        and profile["locations"] == sorted(defaults["locations"])
        and profile["licenseTypes"] == sorted(defaults["license_types"])
    )
    if not same_profile or not HISTORY_FILE.exists():
        return
    existing_import = db.execute("SELECT user_id FROM legacy_migration WHERE id=1").fetchone()
    if existing_import:
        return
    try:
        records = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    for record in records:
        try:
            location, test_type, raw_date = record.split("|", 2)
            available_date = datetime.strptime(raw_date, "%B %d, %Y").date().isoformat()
        except (ValueError, TypeError):
            continue
        if location not in profile["locations"] or test_type not in profile["licenseTypes"] or available_date > profile["bookedDate"]:
            continue
        db.execute(
            "INSERT INTO notifications(user_id,location,test_type,available_date,email_status,found_at) VALUES(?,?,?,?,?,NULL) ON CONFLICT DO NOTHING",
            (user_id, location, test_type, available_date, "recorded"),
        )
    db.execute("INSERT INTO legacy_migration(id,user_id) VALUES(1,?) ON CONFLICT DO NOTHING", (user_id,))


def expire_sessions():
    with get_db() as db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (int(time.time()),))
        db.execute("DELETE FROM password_reset_tokens WHERE expires_at < ?", (int(time.time()),))
        db.execute("DELETE FROM email_verification_tokens WHERE expires_at < ?", (int(time.time()),))


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "RoadTestAlert/1.0"

    def log_message(self, fmt, *args):
        # Avoid logging email addresses, request bodies, or cookies.
        if self.path.startswith("/api"):
            print(f"{self.log_date_time_string()} {self.command} {urlparse(self.path).path}")

    def _json(self, status, payload, headers=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if headers:
            for key, value in headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 64_000:
            raise ValueError("Request is too large.")
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _cookie_header(self, token):
        secure = "; Secure" if os.getenv("APP_SECURE_COOKIE") == "1" else ""
        return f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_SECONDS}{secure}"

    def _set_session(self, user_id):
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        expires = int(time.time()) + SESSION_SECONDS
        with get_db() as db:
            db.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)", (token_hash, user_id, expires))
        return self._cookie_header(token)

    def _current_user(self):
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        morsel = cookie.get(SESSION_COOKIE)
        if not morsel:
            return None
        token_hash = hashlib.sha256(morsel.value.encode("ascii", "ignore")).hexdigest()
        with get_db() as db:
            row = db.execute(
                "SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id "
                "WHERE sessions.token_hash=? AND sessions.expires_at>=?",
                (token_hash, int(time.time())),
            ).fetchone()
        return row

    def _auth_required(self):
        user = self._current_user()
        if not user:
            self._json(401, {"error": "Please sign in to continue."})
            return None
        return user

    def _profile_body(self, body):
        name = str(body.get("name", "")).strip()
        email = str(body.get("email", "")).strip().lower()
        booked_date = str(body.get("bookedDate", ""))
        locations = body.get("locations")
        license_types = body.get("licenseTypes")
        email_alerts = body.get("emailAlerts", True)
        if not isinstance(email_alerts, bool):
            raise ValueError("Choose whether email alerts are on or paused.")
        scan_frequency = body.get("scanFrequencyMinutes", 120)
        if type(scan_frequency) is not int or scan_frequency not in SCAN_FREQUENCIES_MINUTES:
            raise ValueError("Choose a supported automatic check frequency.")
        if not name or len(name) > 80:
            raise ValueError("Enter a name up to 80 characters.")
        if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Enter a valid email address.")
        try:
            date.fromisoformat(booked_date)
        except (ValueError, TypeError):
            raise ValueError("Choose a valid booked test date.")
        allowed_locations = set(load_locations())
        if not isinstance(locations, list) or not locations or len(locations) > len(allowed_locations):
            raise ValueError("Choose at least one test centre.")
        if not isinstance(license_types, list) or not license_types or len(license_types) > 2:
            raise ValueError("Choose at least one road test type.")
        if any(not isinstance(item, str) or item not in allowed_locations for item in locations):
            raise ValueError("Choose a valid test centre.")
        if any(item not in ("G", "G2") for item in license_types):
            raise ValueError("Choose G, G2, or both.")
        return {"name": name, "email": email, "bookedDate": booked_date, "locations": sorted(set(locations)), "licenseTypes": sorted(set(license_types)), "emailAlerts": email_alerts, "scanFrequencyMinutes": scan_frequency}

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            return self._json(200, {"ok": True})
        if path == "/api/config":
            defaults = read_local_defaults()
            return self._json(200, {"availableLocations": load_locations(), "emailConfigured": email_credentials_present()})
        if path == "/api/me":
            user = self._current_user()
            return self._json(200, {"user": profile_from_row(user) if user else None})
        user = self._auth_required()
        if not user:
            return
        if path == "/api/profile":
            return self._json(200, {"profile": profile_from_row(user)})
        if path == "/api/notifications":
            return self._json(200, {"notifications": user_notifications(user["id"])})
        if path == "/api/email-status":
            return self._json(200, {"configured": email_credentials_present()})
        return self._json(404, {"error": "Not found."})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._read_json()
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
            return self._json(400, {"error": "Invalid request data."})

        if path == "/api/auth/register":
            try:
                profile = self._profile_body(body)
                password = body.get("password", "")
                if not isinstance(password, str) or len(password) < 8 or len(password) > 256:
                    raise ValueError("Use a password between 8 and 256 characters.")
                salt, password_hash = hash_password(password)
                with get_db() as db:
                    cursor = db.execute(
                        "INSERT INTO users(name,email,password_salt,password_hash,booked_date,locations_json,license_types_json,email_alerts,email_verified,scan_frequency_minutes,created_at) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
                        (profile["name"], profile["email"], salt, password_hash, profile["bookedDate"], json.dumps(profile["locations"]), json.dumps(profile["licenseTypes"]), int(profile["emailAlerts"]), 0, profile["scanFrequencyMinutes"], datetime.now(timezone.utc).isoformat()),
                    )
                    user_id = cursor.fetchone()["id"]
                    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
                    import_legacy_history_if_matching(db, user_id, profile)
                issue_email_verification(user_id, profile["email"], profile["name"])
            except (sqlite3.IntegrityError, PostgresIntegrityError):
                return self._json(409, {"error": "An account with that email already exists. Sign in instead."})
            except ValueError as error:
                return self._json(400, {"error": str(error)})
            return self._json(201, {"user": profile_from_row(user)}, {"Set-Cookie": self._set_session(user_id)})

        if path == "/api/auth/login":
            email = str(body.get("email", "")).strip().lower()
            password = body.get("password", "")
            if not isinstance(password, str) or len(password) > 256:
                return self._json(401, {"error": "Email or password is incorrect."})
            with get_db() as db:
                user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not user:
                hash_password(password, secrets.token_bytes(16))
                return self._json(401, {"error": "Email or password is incorrect."})
            actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), user["password_salt"], PASSWORD_ITERATIONS)
            if not hmac.compare_digest(actual, user["password_hash"]):
                return self._json(401, {"error": "Email or password is incorrect."})
            return self._json(200, {"user": profile_from_row(user)}, {"Set-Cookie": self._set_session(user["id"])})

        if path == "/api/auth/password-reset/request":
            generic_message = "If an account exists for that email, a password reset link will be sent."
            email = str(body.get("email", "")).strip().lower()
            now = int(time.time())
            with get_db() as db:
                user = db.execute("SELECT id,name,email FROM users WHERE email=?", (email,)).fetchone()
                if user:
                    recent = db.execute(
                        "SELECT created_at FROM password_reset_tokens WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
                        (user["id"],),
                    ).fetchone()
                    if recent and recent["created_at"] > now - 60:
                        return self._json(200, {"message": generic_message})
            if user:
                token = secrets.token_urlsafe(32)
                token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
                with get_db() as db:
                    db.execute("DELETE FROM password_reset_tokens WHERE user_id=?", (user["id"],))
                    db.execute(
                        "INSERT INTO password_reset_tokens(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                        (token_hash, user["id"], now + 3600, now),
                    )
                base_url = os.getenv("APP_BASE_URL", "http://127.0.0.1:5173").rstrip("/")
                reset_link = f"{base_url}/#reset-password?token={token}"
                if not send_password_reset_email(user["email"], user["name"], reset_link):
                    with get_db() as db:
                        db.execute("DELETE FROM password_reset_tokens WHERE token_hash=?", (token_hash,))
            return self._json(200, {"message": generic_message})

        if path == "/api/auth/password-reset/complete":
            token = body.get("token", "")
            password = body.get("password", "")
            if not isinstance(token, str) or not token or not isinstance(password, str) or not 8 <= len(password) <= 256:
                return self._json(400, {"error": "Use a valid reset link and a password between 8 and 256 characters."})
            token_hash = hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()
            now = int(time.time())
            with get_db() as db:
                reset = db.execute(
                    "SELECT user_id FROM password_reset_tokens WHERE token_hash=? AND expires_at>=?",
                    (token_hash, now),
                ).fetchone()
                if not reset:
                    return self._json(400, {"error": "This password reset link is invalid or expired. Request a new one."})
                salt, password_hash = hash_password(password)
                db.execute("UPDATE users SET password_salt=?,password_hash=? WHERE id=?", (salt, password_hash, reset["user_id"]))
                db.execute("DELETE FROM password_reset_tokens WHERE user_id=?", (reset["user_id"],))
                db.execute("DELETE FROM sessions WHERE user_id=?", (reset["user_id"],))
            return self._json(200, {"ok": True})

        if path == "/api/auth/email-verification/complete":
            token = body.get("token", "")
            if not isinstance(token, str) or not token:
                return self._json(400, {"error": "This verification link is invalid or expired. Request a new one from Account settings."})
            token_hash = hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()
            now = int(time.time())
            with get_db() as db:
                verification = db.execute(
                    "SELECT user_id FROM email_verification_tokens WHERE token_hash=? AND expires_at>=?",
                    (token_hash, now),
                ).fetchone()
                if not verification:
                    return self._json(400, {"error": "This verification link is invalid or expired. Request a new one from Account settings."})
                db.execute("UPDATE users SET email_verified=1,last_scan_at=NULL WHERE id=?", (verification["user_id"],))
                db.execute("DELETE FROM email_verification_tokens WHERE user_id=?", (verification["user_id"],))
                user = db.execute("SELECT * FROM users WHERE id=?", (verification["user_id"],)).fetchone()
            return self._json(200, {"user": profile_from_row(user)})

        if path == "/api/auth/logout":
            cookie = SimpleCookie()
            cookie.load(self.headers.get("Cookie", ""))
            morsel = cookie.get(SESSION_COOKIE)
            if morsel:
                token_hash = hashlib.sha256(morsel.value.encode("ascii", "ignore")).hexdigest()
                with get_db() as db:
                    db.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))
            return self._json(200, {"ok": True}, {"Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})

        user = self._auth_required()
        if not user:
            return
        if path == "/api/email-verification/request":
            if user["email_verified"]:
                return self._json(200, {"message": "This email address is already verified."})
            with get_db() as db:
                recent = db.execute(
                    "SELECT created_at FROM email_verification_tokens WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
                    (user["id"],),
                ).fetchone()
            if recent and recent["created_at"] > int(time.time()) - 60:
                return self._json(200, {"message": "A verification link was sent. Check your inbox."})
            if not issue_email_verification(user["id"], user["email"], user["name"]):
                return self._json(503, {"error": "Email delivery is not configured or is unavailable. Try again later."})
            return self._json(200, {"message": "A verification link was sent. Check your inbox."})
        if path == "/api/onboarding/complete":
            with get_db() as db:
                db.execute("UPDATE users SET has_seen_intro=1 WHERE id=?", (user["id"],))
                updated_user = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
            return self._json(200, {"user": profile_from_row(updated_user)})
        if path == "/api/scan":
            try:
                result = scan_user(user["id"])
            except urllib.error.HTTPError as error:
                return self._json(502, {"error": f"Availability source returned HTTP {error.code}. Try again later."})
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                return self._json(502, {"error": "Could not reach the availability source. Check your connection and try again."})
            except RuntimeError as error:
                return self._json(502, {"error": str(error)})
            return self._json(200, result)
        return self._json(404, {"error": "Not found."})

    def do_PUT(self):
        path = urlparse(self.path).path
        user = self._auth_required()
        if not user:
            return
        if path != "/api/profile":
            return self._json(404, {"error": "Not found."})
        try:
            body = self._read_json()
            profile = self._profile_body(body)
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
            return self._json(400, {"error": str(error) or "Invalid profile."})
        new_password = body.get("newPassword", "")
        current_password = body.get("currentPassword", "")
        if not isinstance(new_password, str) or len(new_password) > 256:
            return self._json(400, {"error": "Use a new password between 8 and 256 characters."})
        if new_password and len(new_password) < 8:
            return self._json(400, {"error": "Use a new password between 8 and 256 characters."})
        credential_change = profile["email"] != user["email"].lower() or bool(new_password)
        email_changed = profile["email"] != user["email"].lower()
        if credential_change:
            if not isinstance(current_password, str) or not current_password:
                return self._json(400, {"error": "Enter your current password to change your email or password."})
            actual = hashlib.pbkdf2_hmac("sha256", current_password.encode("utf-8"), user["password_salt"], PASSWORD_ITERATIONS)
            if not hmac.compare_digest(actual, user["password_hash"]):
                return self._json(403, {"error": "Your current password is incorrect."})
        try:
            password_fields = ""
            password_values = []
            if new_password:
                salt, password_hash = hash_password(new_password)
                password_fields = ",password_salt=?,password_hash=?"
                password_values = [salt, password_hash]
            verified_value = 0 if email_changed else int(user["email_verified"])
            with get_db() as db:
                db.execute(
                    f"UPDATE users SET name=?,email=?,booked_date=?,locations_json=?,license_types_json=?,email_alerts=?,email_verified=?,scan_frequency_minutes=?{password_fields} WHERE id=?",
                    [profile["name"], profile["email"], profile["bookedDate"], json.dumps(profile["locations"]), json.dumps(profile["licenseTypes"]), int(profile["emailAlerts"]), verified_value, profile["scanFrequencyMinutes"], *password_values, user["id"]],
                )
                row = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        except (sqlite3.IntegrityError, PostgresIntegrityError):
            return self._json(409, {"error": "That email address is already used by another account."})
        updated_profile = profile_from_row(row)
        if email_changed:
            issue_email_verification(row["id"], row["email"], row["name"])
        return self._json(200, {"profile": updated_profile})


def load_locations():
    try:
        tree = ast.parse(CHECKER_FILE.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                if any(isinstance(target, ast.Name) and target.id == "ALL_LOCATIONS" for target in node.targets):
                    return ast.literal_eval(node.value)
    except (OSError, SyntaxError, ValueError):
        pass
    return []


def scheduled_scans():
    while True:
        time.sleep(SCAN_SCHEDULER_POLL_SECONDS)
        now = datetime.now(timezone.utc)
        with get_db() as db:
            users = db.execute("SELECT id,last_scan_at,scan_frequency_minutes FROM users WHERE email_alerts=1 AND email_verified=1").fetchall()
        due_users = []
        for user in users:
            last_scan = user["last_scan_at"]
            if last_scan:
                last_scan = datetime.fromisoformat(last_scan)
                if last_scan.tzinfo is None:
                    last_scan = last_scan.replace(tzinfo=timezone.utc)
            if last_scan is None or now - last_scan >= timedelta(minutes=user["scan_frequency_minutes"]):
                due_users.append(user)
        if not due_users:
            continue
        try:
            available = fetch_available_dates()
        except Exception:
            continue
        for user in due_users:
            try:
                scan_user(user["id"], available)
            except Exception:
                continue


def main():
    load_dot_env()
    init_db()
    expire_sessions()
    host = os.getenv("ROAD_TEST_API_HOST", "127.0.0.1")
    port = int(os.getenv("ROAD_TEST_API_PORT", "8766"))
    threading.Thread(target=scheduled_scans, name="road-test-scheduler", daemon=True).start()
    server = ThreadingHTTPServer((host, port), ApiHandler)
    print(f"Road Test Alert API listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
