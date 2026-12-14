import unittest

from app.services.model_routing import execute_with_fallback, get_task_profile


class ModelRoutingTests(unittest.TestCase):
    def test_profiles_and_fallback_on_quota_429(self) -> None:
        audit_profile = get_task_profile("auditoria")
        self.assertLessEqual(audit_profile.temperature, 0.2)

        def fake_runner(model_id: str, profile):
            if model_id == "gemini-primary":
                raise RuntimeError("HTTP 429 quota exceeded")
            return f"{model_id}:{profile.mode}:{profile.temperature}"

        chosen, output = execute_with_fallback(
            ["gemini-primary", "ollama-local"],
            fake_runner,
            mode="auditoria",
        )
        self.assertEqual(chosen, "ollama-local")
        self.assertEqual(output, "ollama-local:auditoria:0.1")


if __name__ == "__main__":
    unittest.main()
