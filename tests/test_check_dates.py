import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scanner import check_dates


class CheckerTests(unittest.TestCase):
    def test_cutoff_comparison_accepts_supported_cutoff_formats(self):
        for cutoff in ("Oct 20 2026", "October 20, 2026", "2026-10-20"):
            with self.subTest(cutoff=cutoff):
                self.assertFalse(check_dates.is_after_cutoff("October 20, 2026", cutoff))
                self.assertTrue(check_dates.is_after_cutoff("October 21, 2026", cutoff))

    def test_cutoff_comparison_handles_invalid_dates(self):
        self.assertTrue(check_dates.is_after_cutoff("not a date", "2026-10-20"))
        self.assertFalse(check_dates.is_after_cutoff("October 21, 2026", "not a date"))

    def test_fetch_data_uses_retrying_session_and_returns_text(self):
        response = Mock(text='{"rows":[]}')
        session = Mock()
        session.get.return_value = response
        with patch.object(check_dates.requests, "Session", return_value=session):
            self.assertEqual(check_dates.fetch_data(), '{"rows":[]}')
        response.raise_for_status.assert_called_once_with()
        session.mount.assert_called_once()
        session.get.assert_called_once_with(check_dates.URL, headers=check_dates.HEADERS, timeout=30)

    def test_parse_dates_maps_feed_rows_and_empty_payload(self):
        payload = {"rows": [{"testCentre": "Barrie", "testType": "G", "availableDateLabel": "September 22, 2026", "updatedAtEpochMs": 99}, {"testCentre": "Orillia", "availableDate": "October 2, 2026"}]}
        self.assertEqual(check_dates.parse_dates(json.dumps(payload)), [
            {"location": "Barrie", "test_type": "G", "date": "September 22, 2026", "duration": 99},
            {"location": "Orillia", "test_type": "", "date": "October 2, 2026", "duration": ""},
        ])
        self.assertEqual(check_dates.parse_dates("{}"), [])
        with self.assertRaises(json.JSONDecodeError):
            check_dates.parse_dates("not-json")

    def test_notified_file_load_save_and_cap(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "notified.json"
            with patch.object(check_dates, "NOTIFIED_FILE", str(path)):
                self.assertEqual(check_dates.load_notified(), [])
                check_dates.save_notified([f"id-{i}" for i in range(205)])
                self.assertEqual(check_dates.load_notified(), [f"id-{i}" for i in range(5, 205)])

    def test_send_email_skips_without_credentials(self):
        env = {"SMTP_USERNAME": "", "SMTP_PASSWORD": ""}
        with patch.dict(os.environ, env, clear=False), patch.object(check_dates.smtplib, "SMTP") as smtp_client:
            self.assertFalse(check_dates.send_email([{"location": "Barrie", "test_type": "G", "date": "September 22, 2026"}], "user@example.com"))
        smtp_client.assert_not_called()

    def test_send_email_uses_configured_smtp_sender(self):
        env = {
            "SMTP_USERNAME": "ontariodrivetestnotification@gmail.com",
            "SMTP_PASSWORD": "app-password",
            "EMAIL_FROM_NAME": "Ontario Road Test Alert Bot",
        }
        smtp = Mock()
        smtp.__enter__ = Mock(return_value=smtp)
        smtp.__exit__ = Mock(return_value=False)
        match = {"location": "Barrie", "test_type": "G", "date": "September 22, 2026"}
        with patch.dict(os.environ, env, clear=False), patch.object(check_dates.smtplib, "SMTP", return_value=smtp) as smtp_client:
            self.assertTrue(check_dates.send_email([match], "person@example.test", "Artemis"))
        smtp_client.assert_called_once_with("smtp.gmail.com", 587, timeout=30)
        smtp.login.assert_called_once_with("ontariodrivetestnotification@gmail.com", "app-password")
        message = smtp.send_message.call_args.args[0]
        self.assertEqual(message["From"], "Ontario Road Test Alert Bot <ontariodrivetestnotification@gmail.com>")
        self.assertEqual(message["To"], "person@example.test")
        self.assertIn("Barrie", message.get_body(preferencelist=("plain",)).get_content())
        self.assertIn("Barrie", message.get_body(preferencelist=("html",)).get_content())

    def test_main_filters_and_only_sends_new_earlier_matches(self):
        raw = json.dumps({"rows": [
            {"testCentre": "Barrie", "testType": "G", "availableDateLabel": "September 22, 2026"},
            {"testCentre": "Barrie", "testType": "G", "availableDateLabel": "October 21, 2026"},
            {"testCentre": "Orillia", "testType": "G", "availableDateLabel": "September 20, 2026"},
        ]})
        with patch.object(check_dates, "fetch_data", return_value=raw), patch.object(check_dates, "load_notified", return_value=[]), patch.object(check_dates, "save_notified") as save, patch.object(check_dates, "send_email", return_value=True) as send, patch.object(check_dates, "MY_LOCATIONS", ["Barrie"]), patch.object(check_dates, "MY_LICENSE_TYPES", ["G"]), patch.object(check_dates, "MY_APPOINTMENT", "Oct 20 2026"):
            check_dates.main()
        send.assert_called_once_with([{"location": "Barrie", "test_type": "G", "date": "September 22, 2026", "duration": ""}])
        save.assert_called_once_with(["Barrie|G|September 22, 2026"])

    def test_main_persists_history_without_resending_seen_dates(self):
        raw = json.dumps({"rows": [{"testCentre": "Barrie", "testType": "G", "availableDateLabel": "September 22, 2026"}]})
        with patch.object(check_dates, "fetch_data", return_value=raw), patch.object(check_dates, "load_notified", return_value=["Barrie|G|September 22, 2026"]), patch.object(check_dates, "save_notified") as save, patch.object(check_dates, "send_email") as send, patch.object(check_dates, "MY_LOCATIONS", ["Barrie"]), patch.object(check_dates, "MY_LICENSE_TYPES", ["G"]), patch.object(check_dates, "MY_APPOINTMENT", "Oct 20 2026"):
            check_dates.main()
        send.assert_not_called()
        save.assert_called_once_with(["Barrie|G|September 22, 2026"])


if __name__ == "__main__":
    unittest.main()
