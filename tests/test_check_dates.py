import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_dates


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
        env = {key: "" for key in ("EMAILJS_SERVICE_ID", "EMAILJS_TEMPLATE_ID", "EMAILJS_PUBLIC_KEY", "EMAILJS_PRIVATE_KEY")}
        with patch.dict(os.environ, env, clear=False), patch.object(check_dates.requests, "post") as post:
            self.assertFalse(check_dates.send_email([{"location": "Barrie", "test_type": "G", "date": "September 22, 2026"}], "user@example.com"))
        post.assert_not_called()

    def test_send_email_sends_account_details_and_handles_failures(self):
        env = {"EMAILJS_SERVICE_ID": "service", "EMAILJS_TEMPLATE_ID": "template", "EMAILJS_PUBLIC_KEY": "public", "EMAILJS_PRIVATE_KEY": "private"}
        match = {"location": "Barrie", "test_type": "G", "date": "September 22, 2026"}
        response = Mock(status_code=200)
        with patch.dict(os.environ, env, clear=False), patch.object(check_dates.requests, "post", return_value=response) as post:
            self.assertTrue(check_dates.send_email([match], "person@example.com", "Artemis"))
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["template_params"]["user_email"], "person@example.com")
            self.assertEqual(payload["template_params"]["user_name"], "Artemis")
            self.assertIn("Barrie", payload["template_params"]["message"])
            self.assertIn('href="https://booking.drivetest.ca/"', payload["template_params"]["message"])
            self.assertIn("official DriveTest booking site", payload["template_params"]["message"])
            self.assertEqual(payload["accessToken"], "private")
        with patch.dict(os.environ, env, clear=False), patch.object(check_dates.requests, "post", return_value=Mock(status_code=500, text="failed")):
            self.assertFalse(check_dates.send_email([match]))
        with patch.dict(os.environ, env, clear=False), patch.object(check_dates.requests, "post", side_effect=OSError("offline")):
            self.assertFalse(check_dates.send_email([match]))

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
