from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from app.services.health_checkin import run_health_checkin


class HealthCheckinTests(unittest.TestCase):
    def test_persists_state_and_detects_down_service(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "health_state.json"

            def fake_probe(url: str):
                if "8000" in url:
                    return True, 200, ""
                return False, None, "Connection refused"

            res = run_health_checkin(
                targets={
                    "backend_8000": "http://127.0.0.1:8000/health",
                    "siem_8085": "http://127.0.0.1:8085/health",
                },
                state_file=state_path,
                quiet_start="22:00",
                quiet_end="06:00",
                now=datetime(2026, 12, 13, 14, 30, 0),
                probe=fake_probe,
            )
            self.assertTrue(state_path.exists())
            self.assertFalse(res["quiet_hours_active"])
            self.assertEqual(len(res["alerts"]), 1)
            self.assertIn("siem_8085", res["alerts"][0])


if __name__ == "__main__":
    unittest.main()
