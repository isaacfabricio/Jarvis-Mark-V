import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.services.generation_router import generate_response_with_routing
from cerebro_api import app


class GenerationRouterTests(unittest.TestCase):
    def test_applies_mode_profile_and_falls_back_on_timeout(self) -> None:
        def fake_provider(model_id: str, prompt: str, profile):
            if model_id == "primary-cloud":
                raise TimeoutError("request timed out")
            return f"[{model_id}|temp={profile.temperature}] {prompt}"

        result = generate_response_with_routing(
            prompt="Auditar rota CISO",
            mode="auditoria",
            candidates=["primary-cloud", "local-ollama"],
            provider_call=fake_provider,
        )
        self.assertEqual(result.model_used, "local-ollama")
        self.assertEqual(result.mode, "auditoria")
        self.assertEqual(result.temperature, 0.1)
        self.assertIn("Auditar rota CISO", result.content)

    def test_route_preview_endpoint_requires_auth_and_returns_profile(self) -> None:
        client = TestClient(app)
        with patch.dict(os.environ, {"JARVIS_TOKEN": "test-secret-token"}):
            unauth = client.post(
                "/api/model/route-preview",
                json={"prompt": "Verificar politica", "mode": "auditoria"},
            )
            self.assertEqual(unauth.status_code, 401)

            ok = client.post(
                "/api/model/route-preview",
                headers={"Authorization": "Bearer test-secret-token"},
                json={"prompt": "Verificar politica", "mode": "auditoria"},
            )
            self.assertEqual(ok.status_code, 200)
            body = ok.json()
            self.assertEqual(body["mode"], "auditoria")
            self.assertEqual(body["temperature"], 0.1)


if __name__ == "__main__":
    unittest.main()
