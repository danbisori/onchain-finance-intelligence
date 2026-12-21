import importlib.util
import pathlib
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("wfi_call", pathlib.Path(__file__).parents[1] / "scripts/wfi_call.py")
call = importlib.util.module_from_spec(spec)
spec.loader.exec_module(call)

class CallTests(unittest.TestCase):
    def setUp(self):
        self.now = call.timestamp("2026-12-22T03:20:00+09:00")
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
        self.feed = {"chainId": 56, "token": call.TOKEN, "distributor": call.DISTRIBUTOR, "notification": self.note}

    def test_only_new_important_events(self):
        ids, gap = call.alert_ids(self.feed, self.now, self.now - 15 * 60)
        self.assertEqual(ids, {call.hashlib.sha256(b"a").hexdigest()})
        self.assertFalse(gap)

    def test_stale_and_gap(self):
        self.assertTrue(call.alert_ids(self.feed, self.now + 90 * 60, self.now - 5)[1])
        self.note["monitorStatus"] = "coverage_gap"
        self.assertTrue(call.alert_ids(self.feed, self.now, self.now - 5)[1])

    def test_wrong_identity(self):
        self.feed["chainId"] = 1
        with self.assertRaises(ValueError):
            call.alert_ids(self.feed, self.now, self.now - 5)

    @patch.object(call, "request", return_value={"requestId": "6f1c2a0e-1d2b-4c3d-9e8f-0a1b2c3d4e5f", "status": "ACCEPTED"})
    def test_provider_acceptance(self, request):
        call.place_call(["sample-private", "99", "123", "456", "01000000000"], "연결 테스트", "a" * 64)
        self.assertEqual(request.call_args.args[0], call.PROVIDER + "/group/99/ai-outbound/calls")
        self.assertFalse(request.call_args.kwargs["body"]["record"])
        self.assertEqual(request.call_args.kwargs["body"]["timeLimit"], 60)
        self.assertEqual(request.call_args.kwargs["headers"]["Idempotency-Key"], "a" * 64)

    @patch.object(call, "request", return_value={"status": "FAILED"})
    def test_provider_failure(self, request):
        with self.assertRaises(ValueError):
            call.place_call(["sample-private", "99", "123", "456", "01000000000"], "연결 테스트", "a" * 64)

    @patch.object(call, "request")
    def test_blocks_non_mobile_destination(self, request):
        with self.assertRaises(ValueError):
            call.place_call(["sample-private", "99", "123", "456", "0210000000"], "연결 테스트", "a" * 64)
        request.assert_not_called()

    @patch.object(call, "request")
    def test_disabled_no_network(self, request):
        with patch.dict(call.os.environ, {"GITHUB_REPOSITORY": call.REPO, "GITHUB_REF": "refs/heads/main",
                                         "CALL_MODE": "monitor", "OCI_CALL_ENABLED": "false"}):
            call.main()
        request.assert_not_called()

if __name__ == "__main__":
    unittest.main()
