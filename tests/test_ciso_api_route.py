import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import cerebro_api


class CisoDiagnosticRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(cerebro_api.app)

    def test_rejects_missing_or_invalid_token(self) -> None:
        with patch.dict(os.environ, {"JARVIS_TOKEN": "token-secreto-teste"}, clear=False):
            resp_no_auth = self.client.post(
                "/api/ciso/diagnostic-bundle",
                json={"topic": "teste-seguranca"},
            )
            self.assertEqual(resp_no_auth.status_code, 401)

            resp_bad_auth = self.client.post(
                "/api/ciso/diagnostic-bundle",
                headers={"Authorization": "Bearer token-errado"},
                json={"topic": "teste-seguranca"},
            )
            self.assertEqual(resp_bad_auth.status_code, 401)

    def test_returns_diagnostic_bundle_when_authenticated(self) -> None:
        fake_bundle = {
            "signed": True,
            "verification_state": "VERIFIED",
            "findings_count": 2,
        }
        with (
            patch.dict(os.environ, {"JARVIS_TOKEN": "token-secreto-teste"}, clear=False),
            patch.object(
                cerebro_api.CisoToolkit,
                "run_diagnostic_bundle",
                return_value=fake_bundle,
            ) as mocked_run,
        ):
            resp = self.client.post(
                "/api/ciso/diagnostic-bundle",
                headers={"Authorization": "Bearer token-secreto-teste"},
                json={
                    "topic": "auditoria-avsec-ciso",
                    "focus": "integridade-operacional-e-pqc",
                    "max_findings": 10,
                    "require_approval": True,
                },
            )

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body.get("status"), "ok")
        self.assertEqual(body.get("bundle"), fake_bundle)
        mocked_run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
