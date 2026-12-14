import os
import unittest
from unittest.mock import patch

import cerebro_api
from app.services import self_healing_service


class SecurityHardeningTests(unittest.TestCase):
    def test_normalize_rel_path_blocks_traversal_and_absolute(self) -> None:
        with self.assertRaises(ValueError):
            self_healing_service._normalize_rel_path("../segredo_fora.txt")
        with self.assertRaises(ValueError):
            self_healing_service._normalize_rel_path("C:/Windows/System32/cmd.exe")
        with self.assertRaises(ValueError):
            self_healing_service._normalize_rel_path(".")

    def test_allowed_cors_origins_respects_env_and_defaults(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JARVIS_CORS_ORIGINS", None)
            defaults = cerebro_api._allowed_cors_origins()
            self.assertIn("http://127.0.0.1:8000", defaults)
            self.assertNotIn("*", defaults)

        with patch.dict(
            os.environ,
            {"JARVIS_CORS_ORIGINS": "http://127.0.0.1:8000, http://localhost:5173"},
            clear=False,
        ):
            custom = cerebro_api._allowed_cors_origins()
            self.assertEqual(custom, ["http://127.0.0.1:8000", "http://localhost:5173"])


if __name__ == "__main__":
    unittest.main()
