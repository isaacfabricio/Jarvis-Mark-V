from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ciso_tools import CisoToolkit  # noqa: E402


class CisoToolsTests(unittest.TestCase):
    def test_ingest_and_verify_signed_bundle(self) -> None:
        toolkit = CisoToolkit(dedup_window_sec=60)
        res = toolkit.ingest_and_sign(
            ["401 Unauthorized from 192.168.1.20 on /api/tasks"],
            source="unit-test",
        )
        self.assertEqual(res["detected_events"], 1)
        self.assertGreaterEqual(res["summary"]["total_incidents"], 1)
        self.assertTrue(res["verification"]["passed"])
        self.assertEqual(res["verification"]["session"]["stage"], "VERIFY")
        self.assertEqual(res["verification"]["session"]["actions"]["ingest-01"]["state"], "VERIFIED")

        ok, msg = toolkit.verify_bundle(
            res["summary"],
            res["pqc_envelope"],
            context="jarvis-ciso-siem-summary",
        )
        self.assertTrue(ok, msg)

        tampered = dict(res["summary"], total_events=999)
        ok_bad, _ = toolkit.verify_bundle(
            tampered,
            res["pqc_envelope"],
            context="jarvis-ciso-siem-summary",
        )
        self.assertFalse(ok_bad)

    def test_diagnostic_bundle_requires_approval_and_verifies(self) -> None:
        toolkit = CisoToolkit()
        diag = toolkit.run_diagnostic_bundle(
            ports=[65432],
            urls=["http://127.0.0.1:65432/health"],
        )
        self.assertTrue(diag["bundle"]["surface_audit"]["requires_approval_for_active_actions"])
        self.assertTrue(diag["bundle"]["verification_summary"]["verified"])
        self.assertEqual(diag["bundle"]["verification_summary"]["stage"], "VERIFY")
        self.assertEqual(diag["bundle"]["verification_summary"]["actions"]["diag-siem"], "VERIFIED")
        self.assertEqual(diag["bundle"]["verification_summary"]["actions"]["diag-surface"], "VERIFIED")

        ok, _ = toolkit.verify_bundle(
            diag["bundle"],
            diag["pqc_envelope"],
            context="jarvis-ciso-diagnostic-bundle",
        )
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
