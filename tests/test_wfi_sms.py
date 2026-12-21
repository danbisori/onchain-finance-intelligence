import importlib.util
import pathlib
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("wfi_sms", pathlib.Path(__file__).parents[1] / "scripts/wfi_sms.py")
sms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sms)

class SmsTests(unittest.TestCase):
    def setUp(self):
        self.now = sms.timestamp("2026-12-22T03:20:00+09:00")
        self.note = {
            "schema": "OFI-OCI-notify-v1", "checkedAt": "2026-12-22T03:15:00+09:00",
            "staleAfterMinutes": 90, "monitorStatus": "covered", "events": [
                {"id": "a", "code": "CONTROL_LOG", "severity": "high", "observedAt": "2026-12-22T03:10:00+09:00"},
                {"id": "a", "code": "CONTROL_LOG", "severity": "high", "observedAt": "2026-12-22T03:10:00+09:00"},
                {"id": "b", "code": "CONTROL_LOG", "severity": "high", "observedAt": "2026-12-22T03:01:00+09:00"},
                {"id": "c", "code": "COVERAGE_RECOVERED", "severity": "info", "observedAt": "2026-12-22T03:10:00+09:00"},
                {"id": "d", "code": "CONTROL_LOG", "severity": "high", "observedAt": "2026-12-22T04:10:00+09:00"},
            ],
        }
        self.feed = {"chainId": 56, "token": sms.TOKEN, "distributor": sms.DISTRIBUTOR, "notification": self.note}

    def test_only_new_important_events(self):
        ids, gap = sms.alert_ids(self.feed, self.now, self.now - 15 * 60)
        self.assertEqual(ids, {sms.hashlib.sha256(b"a").hexdigest()})
        self.assertFalse(gap)

    def test_stale_and_gap(self):
        self.assertTrue(sms.alert_ids(self.feed, self.now + 90 * 60, self.now - 5)[1])
        self.note["monitorStatus"] = "coverage_gap"
        self.assertTrue(sms.alert_ids(self.feed, self.now, self.now - 5)[1])

    def test_wrong_identity(self):
        self.feed["chainId"] = 1
        with self.assertRaises(ValueError):
            sms.alert_ids(self.feed, self.now, self.now - 5)

    @patch.object(sms, "request", return_value={"messageList": [{"statusCode": "2000"}], "failedMessageList": []})
    def test_provider_acceptance(self, request):
        sms.send_sms(["sample", "sample-private", "0212345678", "01012345678"], "연결 테스트")
        self.assertEqual(request.call_args.args[0], sms.PROVIDER)
        self.assertEqual(request.call_args.kwargs["body"]["messages"][0]["type"], "SMS")
        self.assertIn("HMAC-SHA256", request.call_args.kwargs["headers"]["Authorization"])

    @patch.object(sms, "request", return_value={"messageList": [], "failedMessageList": [{"statusCode": "3040"}]})
    def test_provider_failure(self, request):
        with self.assertRaises(ValueError):
            sms.send_sms(["sample", "sample-private", "0212345678", "01012345678"], "연결 테스트")

    @patch.object(sms, "request")
    def test_disabled_no_network(self, request):
        with patch.dict(sms.os.environ, {"GITHUB_REPOSITORY": sms.REPO, "GITHUB_REF": "refs/heads/main",
                                         "SMS_MODE": "monitor", "OCI_SMS_ENABLED": "false"}):
            sms.main()
        request.assert_not_called()

if __name__ == "__main__":
    unittest.main()
