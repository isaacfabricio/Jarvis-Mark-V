from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from app.skills.skill_manifest import SkillSpec, validate_skill_dependencies
from app.skills.system_status_skill import SKILL_SPEC, collect_system_status


class SystemStatusSkillTests(unittest.TestCase):
    def test_spec_dependencies_and_status_collection(self) -> None:
        specs = [
            SkillSpec(name="health_checkin", version="1.0.0", permissions=["read:health"]),
            SkillSpec(name="model_routing", version="1.0.0", permissions=["read:routing"]),
            SkillSpec(
                name=SKILL_SPEC["name"],
                version=SKILL_SPEC["version"],
                dependencies=SKILL_SPEC["dependencies"],
                permissions=SKILL_SPEC["permissions"],
            ),
        ]
        self.assertEqual(validate_skill_dependencies(specs), {})

        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "health_state.json"
            out = collect_system_status(
                mode="auditoria",
                targets={"backend_8000": "http://127.0.0.1:8000/health"},
                state_file=state,
                now=datetime(2026, 12, 14, 10, 0, 0),
                probe=lambda url: (True, 200, ""),
            )
            self.assertEqual(out["skill"], "system_status")
            self.assertEqual(out["profile"]["temperature"], 0.1)
            self.assertTrue(out["health"]["services"]["backend_8000"]["healthy"])


if __name__ == "__main__":
    unittest.main()
