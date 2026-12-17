import hashlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backend.server as app


PROFILE = {
    "name": "Test Driver",
    "email": "driver@example.test",
    "bookedDate": "2030-10-20",
    "locations": ["Barrie"],
    "licenseTypes": ["G"],
    "emailAlerts": True,
    "scanFrequencyMinutes": 120,
}


class ServerFunctionsTests(unittest.TestCase):
    def setUp(self):
        self.mode_patch = patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "sqlite"})
        self.mode_patch.start()
        self.addCleanup(self.mode_patch.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.data_patch = patch.object(app, "DATA_DIR", self.data)
        self.db_patch = patch.object(app, "DB_FILE", self.data / "test.sqlite3")
        self.data_patch.start()
        self.db_patch.start()
        app.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.data_patch.stop()
        self.temp.cleanup()

    def add_user(self, profile=None, email_alerts=1):
        profile = {**PROFILE, **(profile or {})}
        salt, password_hash = app.hash_password("Password123")
        with app.get_db() as db:
            cursor = db.execute(
                "INSERT INTO users(name,email,password_salt,password_hash,booked_date,locations_json,license_types_json,email_alerts,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (profile["name"], profile["email"], salt, password_hash, profile["bookedDate"], json.dumps(profile["locations"]), json.dumps(profile["licenseTypes"]), email_alerts, datetime.now(timezone.utc).isoformat()),
            )
            return cursor.lastrowid

    def test_load_dot_env_does_not_override_existing_process_values(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            Path(temp_dir, ".env").write_text("RTA_TEST_VALUE=file\nRTA_OTHER='quoted value'\n# ignored\n", encoding="utf-8")
            with patch.object(app, "ROOT", Path(temp_dir)), patch.dict(os.environ, {"RTA_TEST_VALUE": "process"}, clear=True):
                app.load_dot_env()
                self.assertEqual(os.environ["RTA_TEST_VALUE"], "process")
                self.assertEqual(os.environ["RTA_OTHER"], "quoted value")

    def test_read_local_defaults_and_location_list_parse_checker_settings(self):
        source = "MY_NAME='Artemis'\nMY_LOCATIONS=['Barrie','Orillia']\nMY_LICENSE_TYPES=['G']\nMY_APPOINTMENT='Oct 20 2026'\nALL_LOCATIONS=['Barrie','Orillia']\n"
        with tempfile.TemporaryDirectory() as temp_dir:
            checker = Path(temp_dir, "check_dates.py")
            checker.write_text(source, encoding="utf-8")
            with patch.object(app, "CHECKER_FILE", checker):
                self.assertEqual(app.read_local_defaults(), {"name": "Artemis", "locations": ["Barrie", "Orillia"], "license_types": ["G"], "booked_date": "2026-10-20"})
                self.assertEqual(app.load_locations(), ["Barrie", "Orillia"])
                checker.write_text("invalid = [", encoding="utf-8")
                self.assertEqual(app.read_local_defaults()["name"], "")
                self.assertEqual(app.load_locations(), [])

    def test_get_db_and_init_db_create_schema_and_preserve_email_preferences(self):
        with app.get_db() as db:
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            db.execute("INSERT INTO users(name,email,password_salt,password_hash,booked_date,locations_json,license_types_json,email_alerts,created_at) VALUES(?,?,?,?,?,?,?,?,?)", ("Old", "old@example.test", b"s", b"h", "2030-10-20", "[]", '["G"]', 0, "now"))
            db.execute("ALTER TABLE users DROP COLUMN email_verified")
            db.execute("ALTER TABLE users DROP COLUMN scan_frequency_minutes")
        app.init_db()
        with app.get_db() as db:
            row = db.execute("SELECT email_alerts,email_verified,scan_frequency_minutes FROM users WHERE email='old@example.test'").fetchone()
            self.assertEqual(row["email_alerts"], 0)
            self.assertEqual(row["email_verified"], 1)
            self.assertEqual(row["scan_frequency_minutes"], 120)
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"users", "sessions", "notifications", "legacy_migration"}.issubset(tables))

    def test_profile_conversion_password_hash_and_feed_dates(self):
        user_id = self.add_user()
        with app.get_db() as db:
            row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            self.assertEqual(app.profile_from_row(row)["bookedDate"], "2030-10-20")
            self.assertTrue(app.profile_from_row(row)["emailAlerts"])
            self.assertTrue(app.profile_from_row(row)["emailVerified"])
            self.assertEqual(app.profile_from_row(row)["scanFrequencyMinutes"], 120)
        salt, password_hash = app.hash_password("secret123")
        self.assertEqual(len(salt), 16)
        self.assertEqual(hashlib.pbkdf2_hmac("sha256", b"secret123", salt, app.PASSWORD_ITERATIONS), password_hash)
        self.assertEqual(app.parse_feed_date("September 22, 2030"), "2030-09-22")
        self.assertEqual(app.parse_feed_date("Sep 22, 2030"), "2030-09-22")
        self.assertEqual(app.parse_feed_date("2030-09-22"), "2030-09-22")
        self.assertIsNone(app.parse_feed_date(""))
        self.assertIsNone(app.parse_feed_date("unknown"))

    def test_existing_accounts_are_marked_as_having_seen_intro_during_migration(self):
        user_id = self.add_user()
        with app.get_db() as db:
            db.execute("ALTER TABLE users DROP COLUMN has_seen_intro")
        app.init_db()
        with app.get_db() as db:
            row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        self.assertTrue(app.profile_from_row(row)["hasSeenIntro"])

    def test_fetch_available_dates_from_fixture_and_remote_response(self):
        fixture = self.data / "feed.json"
        fixture.write_text(json.dumps({"rows": [
            {"testCentre": "Barrie", "testType": "G", "availableDateLabel": "September 22, 2030"},
            {"testCentre": "Bad", "testType": "G", "availableDate": "invalid"},
        ]}), encoding="utf-8")
        with patch.dict(os.environ, {"ROAD_TEST_FEED_FILE": str(fixture)}):
            self.assertEqual(app.fetch_available_dates(), [{"location": "Barrie", "testType": "G", "date": "2030-09-22"}])
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps({"rows": [{"testCentre": "Orillia", "testType": "G2", "availableDate": "2030-09-20"}]}).encode()
        with patch.dict(os.environ, {"ROAD_TEST_FEED_FILE": ""}), patch.object(app.urllib.request, "urlopen", return_value=response) as urlopen:
            self.assertEqual(app.fetch_available_dates(), [{"location": "Orillia", "testType": "G2", "date": "2030-09-20"}])
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 30)

    def test_smtp_email_configuration_and_existing_email_sender_adapter(self):
        with patch.dict(os.environ, {"SMTP_USERNAME": "", "SMTP_PASSWORD": ""}, clear=False):
            self.assertFalse(app.email_credentials_present())
        with patch.dict(os.environ, {"SMTP_USERNAME": "bot@example.test", "SMTP_PASSWORD": "secret"}, clear=False):
            self.assertTrue(app.email_credentials_present())
        from scanner import check_dates
        profile = {"name": "Artemis", "email": "a@example.test"}
        matches = [{"location": "Barrie", "testType": "G", "date": "2030-09-22"}]
        with patch.object(check_dates, "send_email", return_value=True) as send, patch.object(check_dates, "MY_NAME", "original"):
            self.assertTrue(app.send_email(profile, matches))
        send.assert_called_once_with([{"location": "Barrie", "test_type": "G", "date": "2030-09-22"}], recipient_email="a@example.test", user_name="Artemis")

    def test_password_reset_email_uses_configured_smtp_and_link(self):
        with patch.dict(os.environ, {"SMTP_USERNAME": "bot@example.test", "SMTP_PASSWORD": "secret"}), patch.object(app.smtplib, "SMTP") as smtp:
            self.assertTrue(app.send_password_reset_email("driver@example.test", "Test Driver", "https://alerts.example.test/reset#token"))
        message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(message["To"], "driver@example.test")
        self.assertIn("https://alerts.example.test/reset#token", message.get_content())
        with patch.dict(os.environ, {"SMTP_USERNAME": "", "SMTP_PASSWORD": ""}):
            self.assertFalse(app.send_password_reset_email("driver@example.test", "Test Driver", "https://alerts.example.test/reset"))

    def test_email_verification_sender_uses_configured_smtp_and_link(self):
        with patch.dict(os.environ, {"SMTP_USERNAME": "bot@example.test", "SMTP_PASSWORD": "secret"}), patch.object(app.smtplib, "SMTP") as smtp:
            self.assertTrue(app.send_email_verification_email("driver@example.test", "Test Driver", "https://alerts.example.test/verify#token"))
        message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(message["To"], "driver@example.test")
        self.assertIn("https://alerts.example.test/verify#token", message.get_content())
        self.assertIn("expires in 24 hours", message.get_content())

    def test_get_matches_filters_deduplicates_and_sorts(self):
        profile = {"bookedDate": "2030-10-20", "locations": ["Barrie"], "licenseTypes": ["G"]}
        rows = [
            {"location": "Barrie", "testType": "G", "date": "2030-09-30"},
            {"location": "Barrie", "testType": "G", "date": "2030-09-22"},
            {"location": "Barrie", "testType": "G", "date": "2030-09-22"},
            {"location": "Orillia", "testType": "G", "date": "2030-09-20"},
            {"location": "Barrie", "testType": "G2", "date": "2030-09-20"},
            {"location": "Barrie", "testType": "G", "date": "2030-10-21"},
        ]
        self.assertEqual(app.get_matches(profile, rows), [rows[1], rows[0]])

    def test_scan_user_emails_once_saves_history_and_retries_failures(self):
        user_id = self.add_user()
        available = [{"location": "Barrie", "testType": "G", "date": "2030-09-22"}]
        with patch.object(app, "send_email", return_value=True) as send:
            first = app.scan_user(user_id, available)
            second = app.scan_user(user_id, available)
        self.assertEqual((first["new"], first["emailStatus"]), (1, "sent"))
        self.assertEqual((second["new"], second["emailStatus"]), (0, "none"))
        send.assert_called_once()
        self.assertEqual(app.user_notifications(user_id)[0]["emailStatus"], "sent")

        failed_user = self.add_user({"email": "retry@example.test"})
        with patch.object(app, "send_email", return_value=False) as send_failed:
            failed = app.scan_user(failed_user, available)
            retried = app.scan_user(failed_user, available)
        self.assertEqual(failed["emailStatus"], "failed")
        self.assertEqual(retried["new"], 1)
        self.assertEqual(send_failed.call_count, 2)

    def test_scan_user_handles_missing_account_and_empty_matches(self):
        with self.assertRaisesRegex(ValueError, "Account not found"):
            app.scan_user(999, [])
        user_id = self.add_user()
        with patch.object(app, "send_email") as send:
            result = app.scan_user(user_id, [{"location": "Orillia", "testType": "G", "date": "2030-09-20"}])
        self.assertEqual(result["matching"], 0)
        send.assert_not_called()
        self.assertEqual(app.user_notifications(user_id), [])

    def test_scan_user_records_matches_without_email_when_alerts_are_paused(self):
        user_id = self.add_user({"email": "paused@example.test"}, email_alerts=0)
        available = [{"location": "Barrie", "testType": "G", "date": "2030-09-22"}]
        with patch.object(app, "send_email") as send:
            result = app.scan_user(user_id, available)
        self.assertEqual(result["emailStatus"], "off")
        send.assert_not_called()
        self.assertEqual(app.user_notifications(user_id)[0]["emailStatus"], "recorded")

    def test_unverified_matches_wait_for_email_verification_before_sending(self):
        user_id = self.add_user({"email": "unverified@example.test"})
        with app.get_db() as db:
            db.execute("UPDATE users SET email_verified=0 WHERE id=?", (user_id,))
        available = [{"location": "Barrie", "testType": "G", "date": "2030-09-22"}]
        with patch.object(app, "send_email", return_value=True) as send:
            pending = app.scan_user(user_id, available)
            self.assertEqual(pending["emailStatus"], "off")
            self.assertEqual(app.user_notifications(user_id)[0]["emailStatus"], "pending_verification")
            send.assert_not_called()
            with app.get_db() as db:
                db.execute("UPDATE users SET email_verified=1 WHERE id=?", (user_id,))
            verified = app.scan_user(user_id, available)
        self.assertEqual((verified["new"], verified["emailStatus"]), (1, "sent"))
        send.assert_called_once()
        self.assertEqual(app.user_notifications(user_id)[0]["emailStatus"], "sent")

    def test_user_notifications_maps_and_orders_database_rows(self):
        user_id = self.add_user()
        with app.get_db() as db:
            for date_value in ("2030-09-22", "2030-09-30"):
                db.execute("INSERT INTO notifications(user_id,location,test_type,available_date,email_status,found_at) VALUES(?,?,?,?,?,?)", (user_id, "Barrie", "G", date_value, "recorded", "2030-01-01T00:00:00+00:00"))
        result = app.user_notifications(user_id)
        self.assertEqual([item["date"] for item in result], ["2030-09-22", "2030-09-30"])
        self.assertEqual(result[0]["testType"], "G")

    def test_legacy_import_matches_profile_filters_bad_rows_and_runs_once(self):
        user_id = self.add_user({"name": "Artemis", "email": "legacy@example.test", "bookedDate": "2026-10-20", "locations": ["Barrie", "Orillia"], "licenseTypes": ["G"]})
        history = self.data / "notified_dates.json"
        history.write_text(json.dumps(["Barrie|G|September 22, 2026", "Orillia|G|October 21, 2026", "Barrie|G2|September 20, 2026", "bad row"]), encoding="utf-8")
        profile = {"name": "Artemis", "bookedDate": "2026-10-20", "locations": ["Barrie", "Orillia"], "licenseTypes": ["G"]}
        defaults = {"name": "Artemis", "booked_date": "2026-10-20", "locations": ["Barrie", "Orillia"], "license_types": ["G"]}
        with patch.object(app, "HISTORY_FILE", history), patch.object(app, "read_local_defaults", return_value=defaults):
            with app.get_db() as db:
                app.import_legacy_history_if_matching(db, user_id, profile)
                app.import_legacy_history_if_matching(db, user_id, profile)
                rows = db.execute("SELECT location,test_type,available_date FROM notifications WHERE user_id=?", (user_id,)).fetchall()
                marker = db.execute("SELECT user_id FROM legacy_migration WHERE id=1").fetchone()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["available_date"], "2026-09-22")
        self.assertEqual(marker["user_id"], user_id)

    def test_expire_sessions_removes_only_expired_tokens(self):
        user_id = self.add_user()
        with app.get_db() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?)", ("expired", user_id, int(app.time.time()) - 10))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", ("active", user_id, int(app.time.time()) + 100))
        app.expire_sessions()
        with app.get_db() as db:
            self.assertEqual([row[0] for row in db.execute("SELECT token_hash FROM sessions")], ["active"])

    def test_handler_json_read_cookie_and_log_helpers(self):
        fake = SimpleNamespace(headers={"Content-Length": "2"}, rfile=io.BytesIO(b"{}"))
        self.assertEqual(app.ApiHandler._read_json(fake), {})
        fake.headers = {"Content-Length": "64001"}
        with self.assertRaisesRegex(ValueError, "too large"):
            app.ApiHandler._read_json(fake)
        self.assertIn("HttpOnly; SameSite=Lax", app.ApiHandler._cookie_header(fake, "token"))
        with patch.dict(os.environ, {"APP_SECURE_COOKIE": "1"}):
            self.assertIn("; Secure", app.ApiHandler._cookie_header(fake, "token"))
        output = io.StringIO()
        with patch("sys.stdout", output):
            app.ApiHandler.log_message(SimpleNamespace(path="/api/me", command="GET", log_date_time_string=lambda: "now"), "ignored %s", "private")
        self.assertEqual(output.getvalue().strip(), "now GET /api/me")

    def test_scheduled_scans_only_scans_due_accounts(self):
        first = self.add_user({"email": "one@example.test"})
        second = self.add_user({"email": "two@example.test"})
        paused = self.add_user({"email": "paused@example.test"}, email_alerts=0)
        unverified = self.add_user({"email": "unverified@example.test"})
        with app.get_db() as db:
            db.execute("UPDATE users SET last_scan_at=?,scan_frequency_minutes=1440 WHERE id=?", (datetime.now(timezone.utc).isoformat(), second))
            db.execute("UPDATE users SET last_scan_at=?,scan_frequency_minutes=60 WHERE id=?", ((datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(), first))
            db.execute("UPDATE users SET last_scan_at=?,email_verified=0 WHERE id=?", ((datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(), unverified))
        class StopLoop(Exception):
            pass
        with patch.object(app.time, "sleep", side_effect=[None, StopLoop]), patch.object(app, "fetch_available_dates", return_value=[{"location": "Barrie", "testType": "G", "date": "2030-09-22"}]) as fetch, patch.object(app, "scan_user") as scan:
            with self.assertRaises(StopLoop):
                app.scheduled_scans()
        fetch.assert_called_once_with()
        self.assertEqual([call.args[0] for call in scan.call_args_list], [first])
        self.assertNotIn(paused, [call.args[0] for call in scan.call_args_list])
        self.assertNotIn(unverified, [call.args[0] for call in scan.call_args_list])

    def test_main_initializes_expires_starts_scheduler_and_closes_server(self):
        fake_server = Mock()
        fake_server.serve_forever.side_effect = KeyboardInterrupt
        with patch.dict(os.environ, {"ROAD_TEST_API_HOST": "127.0.0.1", "ROAD_TEST_API_PORT": "8766"}), patch.object(app, "load_dot_env") as load_env, patch.object(app, "init_db") as init_db, patch.object(app, "expire_sessions") as expire, patch.object(app.threading, "Thread") as thread, patch.object(app, "ThreadingHTTPServer", return_value=fake_server) as server_factory:
            app.main()
        load_env.assert_called_once_with()
        init_db.assert_called_once_with()
        expire.assert_called_once_with()
        thread.return_value.start.assert_called_once_with()
        server_factory.assert_called_once_with(("127.0.0.1", 8766), app.ApiHandler)
        fake_server.server_close.assert_called_once_with()


class HandlerHarness(app.ApiHandler):
    def __init__(self, method, path, body=None, cookie=None):
        payload = body or b""
        self.command = method
        self.path = path
        self.headers = {"Content-Length": str(len(payload))}
        if cookie:
            self.headers["Cookie"] = cookie
        self.rfile = io.BytesIO(payload)
        self.wfile = io.BytesIO()
        self.status = None
        self.response_headers = {}

    def send_response(self, status, message=None):
        self.status = status

    def send_header(self, key, value):
        self.response_headers[key] = value

    def end_headers(self):
        pass

    def result(self):
        return self.status, json.loads(self.wfile.getvalue().decode("utf-8")), self.response_headers


class ApiEndpointTests(unittest.TestCase):
    def setUp(self):
        self.mode_patch = patch.dict(os.environ, {"ROAD_TEST_DB_MODE": "sqlite"})
        self.mode_patch.start()
        self.addCleanup(self.mode_patch.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.data_patch = patch.object(app, "DATA_DIR", self.data)
        self.db_patch = patch.object(app, "DB_FILE", self.data / "api.sqlite3")
        self.data_patch.start()
        self.db_patch.start()
        app.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.data_patch.stop()
        self.temp.cleanup()

    def request(self, method, path, payload=None, cookie=None, raw=None):
        body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
        handler = HandlerHarness(method, path, body, cookie)
        getattr(handler, f"do_{method}")()
        return handler.result()

    def register(self, email="driver@example.test", password="Password8"):
        profile = {**PROFILE, "email": email, "password": password}
        status, payload, headers = self.request("POST", "/api/auth/register", profile)
        return status, payload, headers.get("Set-Cookie", "").split(";", 1)[0]

    def test_public_and_authenticated_get_routes(self):
        self.assertEqual(self.request("GET", "/api/health")[1], {"ok": True})
        status, config, _ = self.request("GET", "/api/config")
        self.assertEqual(status, 200)
        self.assertIn("Barrie", config["availableLocations"])
        self.assertIsNone(self.request("GET", "/api/me")[1]["user"])
        self.assertEqual(self.request("GET", "/api/profile")[0], 401)
        self.assertEqual(self.request("GET", "/api/notifications")[0], 401)
        _, _, cookie = self.register()
        self.assertEqual(self.request("GET", "/api/profile", cookie=cookie)[0], 200)
        self.assertEqual(self.request("GET", "/api/notifications", cookie=cookie)[1], {"notifications": []})
        self.assertIn("configured", self.request("GET", "/api/email-status", cookie=cookie)[1])
        self.assertEqual(self.request("GET", "/api/unknown", cookie=cookie)[0], 404)

    def test_profile_persists_pause_and_check_frequency_preferences(self):
        status, body, cookie = self.register()
        self.assertEqual(status, 201)
        self.assertEqual(body["user"]["scanFrequencyMinutes"], 120)
        updated = {**PROFILE, "emailAlerts": False, "scanFrequencyMinutes": 360}
        status, result, _ = self.request("PUT", "/api/profile", updated, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertFalse(result["profile"]["emailAlerts"])
        self.assertEqual(result["profile"]["scanFrequencyMinutes"], 360)
        with app.get_db() as db:
            row = db.execute("SELECT email_alerts,scan_frequency_minutes FROM users WHERE email=?", (PROFILE["email"],)).fetchone()
        self.assertEqual((row["email_alerts"], row["scan_frequency_minutes"]), (0, 360))
        self.assertEqual(self.request("PUT", "/api/profile", {**updated, "scanFrequencyMinutes": 5}, cookie=cookie)[0], 400)

    def test_email_verification_resend_and_completion_enable_alerts(self):
        with patch.object(app, "send_email_verification_email", return_value=False):
            status, body, cookie = self.register()
        self.assertEqual(status, 201)
        self.assertFalse(body["user"]["emailVerified"])
        with patch.object(app, "send_email_verification_email", return_value=True) as send, patch.dict(os.environ, {"APP_BASE_URL": "https://alerts.example.test"}):
            status, result, _ = self.request("POST", "/api/email-verification/request", {}, cookie=cookie)
            self.assertEqual((status, result["message"]), (200, "A verification link was sent. Check your inbox."))
            send.assert_called_once_with(PROFILE["email"], PROFILE["name"], send.call_args.args[2])
            verification_link = send.call_args.args[2]
            token = verification_link.split("token=", 1)[1]
            self.assertTrue(verification_link.startswith("https://alerts.example.test/#verify-email?token="))
            with app.get_db() as db:
                row = db.execute("SELECT token_hash FROM email_verification_tokens").fetchone()
            self.assertEqual(row["token_hash"], hashlib.sha256(token.encode("ascii")).hexdigest())
            status, _, _ = self.request("POST", "/api/email-verification/request", {}, cookie=cookie)
            self.assertEqual(status, 200)
            send.assert_called_once()
        with app.get_db() as db:
            db.execute("UPDATE users SET last_scan_at=? WHERE email=?", (datetime.now(timezone.utc).isoformat(), PROFILE["email"]))

        status, result, _ = self.request("POST", "/api/auth/email-verification/complete", {"token": token})
        self.assertEqual(status, 200)
        self.assertTrue(result["user"]["emailVerified"])
        self.assertIsNone(result["user"]["lastScanAt"])
        self.assertTrue(self.request("GET", "/api/me", cookie=cookie)[1]["user"]["emailVerified"])
        self.assertEqual(self.request("POST", "/api/auth/email-verification/complete", {"token": token})[0], 400)
        self.assertEqual(self.request("POST", "/api/email-verification/request", {}, cookie=cookie)[1]["message"], "This email address is already verified.")

    def test_registration_sends_a_hashed_email_verification_link(self):
        with patch.object(app, "send_email_verification_email", return_value=True) as send, patch.dict(os.environ, {"APP_BASE_URL": "https://alerts.example.test"}):
            status, body, _ = self.register()
        self.assertEqual(status, 201)
        self.assertFalse(body["user"]["emailVerified"])
        send.assert_called_once()
        self.assertEqual(send.call_args.args[:2], (PROFILE["email"], PROFILE["name"]))
        verification_link = send.call_args.args[2]
        token = verification_link.split("token=", 1)[1]
        self.assertTrue(verification_link.startswith("https://alerts.example.test/#verify-email?token="))
        with app.get_db() as db:
            saved_hash = db.execute("SELECT token_hash FROM email_verification_tokens").fetchone()["token_hash"]
        self.assertEqual(saved_hash, hashlib.sha256(token.encode("ascii")).hexdigest())

    def test_changing_email_requires_verification_again(self):
        with patch.object(app, "send_email_verification_email", return_value=False):
            _, _, cookie = self.register()
        with app.get_db() as db:
            db.execute("UPDATE users SET email_verified=1 WHERE email=?", (PROFILE["email"],))
        updated = {**PROFILE, "email": "new-address@example.test", "currentPassword": "Password8"}
        with patch.object(app, "send_email_verification_email", return_value=True) as send:
            status, result, _ = self.request("PUT", "/api/profile", updated, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertFalse(result["profile"]["emailVerified"])
        self.assertEqual(send.call_args.args[:2], ("new-address@example.test", PROFILE["name"]))

    def test_password_reset_hides_account_lookup_and_tokens_are_single_use(self):
        _, _, cookie = self.register()
        generic = "If an account exists for that email, a password reset link will be sent."
        with patch.object(app, "send_password_reset_email", return_value=True) as send, patch.dict(os.environ, {"APP_BASE_URL": "https://alerts.example.test"}):
            status, unknown, _ = self.request("POST", "/api/auth/password-reset/request", {"email": "missing@example.test"})
            self.assertEqual((status, unknown["message"]), (200, generic))
            send.assert_not_called()
            status, known, _ = self.request("POST", "/api/auth/password-reset/request", {"email": PROFILE["email"].upper()})
            self.assertEqual((status, known["message"]), (200, generic))
            send.assert_called_once()
            reset_link = send.call_args.args[2]
            self.assertTrue(reset_link.startswith("https://alerts.example.test/#reset-password?token="))
            token = reset_link.split("token=", 1)[1]
            with app.get_db() as db:
                saved_hash = db.execute("SELECT token_hash FROM password_reset_tokens").fetchone()["token_hash"]
            self.assertEqual(saved_hash, hashlib.sha256(token.encode("ascii")).hexdigest())
            status, repeated, _ = self.request("POST", "/api/auth/password-reset/request", {"email": PROFILE["email"]})
            self.assertEqual((status, repeated["message"]), (200, generic))
            send.assert_called_once()

        status, result, _ = self.request("POST", "/api/auth/password-reset/complete", {"token": token, "password": "NewPassword8"})
        self.assertEqual((status, result), (200, {"ok": True}))
        self.assertIsNone(self.request("GET", "/api/me", cookie=cookie)[1]["user"])
        self.assertEqual(self.request("POST", "/api/auth/login", {"email": PROFILE["email"], "password": "Password8"})[0], 401)
        self.assertEqual(self.request("POST", "/api/auth/login", {"email": PROFILE["email"], "password": "NewPassword8"})[0], 200)
        self.assertEqual(self.request("POST", "/api/auth/password-reset/complete", {"token": token, "password": "AnotherPassword8"})[0], 400)

    def test_register_login_update_profile_scan_logout_flow(self):
        status, body, cookie = self.register()
        self.assertEqual(status, 201)
        self.assertEqual(body["user"]["email"], PROFILE["email"])
        self.assertFalse(body["user"]["hasSeenIntro"])
        status, intro, _ = self.request("POST", "/api/onboarding/complete", {}, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertTrue(intro["user"]["hasSeenIntro"])
        self.assertIn("HttpOnly", self.request("POST", "/api/auth/register", {**PROFILE, "email": "cookie@example.test", "password": "Password8"})[2]["Set-Cookie"])
        status, login, login_headers = self.request("POST", "/api/auth/login", {"email": PROFILE["email"].upper(), "password": "Password8"})
        self.assertEqual(status, 200)
        self.assertEqual(login["user"]["email"], PROFILE["email"])
        self.assertTrue(login["user"]["hasSeenIntro"])
        login_cookie = login_headers["Set-Cookie"].split(";", 1)[0]
        changed = {**PROFILE, "bookedDate": "2030-10-10"}
        status, updated, _ = self.request("PUT", "/api/profile", changed, cookie=login_cookie)
        self.assertEqual((status, updated["profile"]["bookedDate"]), (200, "2030-10-10"))
        scan_result = {"checked": 2, "matching": 1, "new": 1, "emailStatus": "sent", "matches": []}
        with patch.object(app, "scan_user", return_value=scan_result) as scan:
            self.assertEqual(self.request("POST", "/api/scan", {}, cookie=login_cookie)[1], scan_result)
        scan.assert_called_once()
        logout_status, _, _ = self.request("POST", "/api/auth/logout", {}, cookie=login_cookie)
        self.assertEqual(logout_status, 200)
        self.assertIsNone(self.request("GET", "/api/me")[1]["user"])

    def test_account_email_and_password_changes_require_current_password(self):
        _, _, cookie = self.register()
        email_change = {**PROFILE, "email": "updated@example.test"}
        status, error, _ = self.request("PUT", "/api/profile", email_change, cookie=cookie)
        self.assertEqual(status, 400)
        self.assertIn("current password", error["error"])
        status, error, _ = self.request("PUT", "/api/profile", {**email_change, "currentPassword": "wrongpass"}, cookie=cookie)
        self.assertEqual(status, 403)
        status, error, _ = self.request("PUT", "/api/profile", {**PROFILE, "currentPassword": "Password8", "newPassword": "short"}, cookie=cookie)
        self.assertEqual(status, 400)
        status, updated, _ = self.request("PUT", "/api/profile", {**email_change, "currentPassword": "Password8", "newPassword": "Betterpass8"}, cookie=cookie)
        self.assertEqual((status, updated["profile"]["email"]), (200, "updated@example.test"))
        self.assertEqual(self.request("POST", "/api/auth/login", {"email": PROFILE["email"], "password": "Password8"})[0], 401)
        self.assertEqual(self.request("POST", "/api/auth/login", {"email": "updated@example.test", "password": "Password8"})[0], 401)
        self.assertEqual(self.request("POST", "/api/auth/login", {"email": "updated@example.test", "password": "Betterpass8"})[0], 200)

    def test_post_and_put_validation_conflicts_and_invalid_json(self):
        self.assertEqual(self.register(password="short")[0], 400)
        self.assertEqual(self.register()[0], 201)
        self.assertEqual(self.register()[0], 409)
        self.assertEqual(self.request("POST", "/api/auth/login", {"email": PROFILE["email"], "password": "incorrect"})[0], 401)
        self.assertEqual(self.request("POST", "/api/auth/register", raw=b"{")[0], 400)
        self.assertEqual(self.request("POST", "/api/auth/register", raw=b"x" * 64001)[0], 400)
        self.assertEqual(self.request("PUT", "/api/profile", PROFILE)[0], 401)
        self.assertEqual(self.request("POST", "/api/onboarding/complete", {})[0], 401)
        _, _, cookie = self.register(email="person@example.test")
        self.assertEqual(self.request("PUT", "/api/profile", {**PROFILE, "bookedDate": "invalid"}, cookie=cookie)[0], 400)
        self.assertEqual(self.request("PUT", "/api/other", PROFILE, cookie=cookie)[0], 404)
        self.assertEqual(self.request("POST", "/api/other", {}, cookie=cookie)[0], 404)


if __name__ == "__main__":
    unittest.main()
