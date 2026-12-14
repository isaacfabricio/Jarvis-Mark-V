from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "siem-dashboard"))

from siem_core import SiemEngine, analyze_line  # noqa: E402


class SiemEngineTests(unittest.TestCase):
    def test_detects_web_and_ops_rules(self) -> None:
        ev_auth = analyze_line("401 Unauthorized from 192.168.0.10 on /api/login", "auth")
        self.assertIsNotNone(ev_auth)
        self.assertEqual(ev_auth.rule_id, "SIEM-001")
        self.assertEqual(ev_auth.metadata.get("ip"), "192.168.0.10")
        self.assertTrue(len(ev_auth.playbook) > 0)

        ev_ops = analyze_line("Nao conformidade detectada em auditoria do posto", "ops")
        self.assertIsNotNone(ev_ops)
        self.assertEqual(ev_ops.rule_id, "SIEM-004")

    def test_deduplicates_within_window_and_persists_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store = Path(tmpdir) / "siem_events.jsonl"
            eng1 = SiemEngine(dedup_window_sec=60, storage_path=store)
            eng1.ingest_lines(
                [
                    "401 Unauthorized from 10.0.0.1 on /api/tasks",
                    "401 Unauthorized from 10.0.0.1 on /api/tasks",
                ],
                source="test",
            )
            self.assertEqual(len(eng1.events), 2)
            self.assertEqual(len(eng1.incidents), 1)
            self.assertEqual(eng1.incidents[0].occurrences, 2)

            eng2 = SiemEngine(dedup_window_sec=60, storage_path=store)
            self.assertEqual(len(eng2.events), 2)
            self.assertEqual(len(eng2.incidents), 1)


if __name__ == "__main__":
    unittest.main()
