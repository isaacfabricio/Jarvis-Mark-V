from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from app.services.ciso_alert_bridge import collect_proactive_security_alerts
from app.services.generation_router import resolve_ollama_model, route_chat_turn
from app.services.model_routing import ModelCandidateSpec, rank_candidates_by_policy
from app.services.self_healing_advisor import build_llm_healing_proposal
from app.skills.skill_manifest import SkillSpec, validate_skill_dependencies


class RouterSkillsHealingCisoTests(unittest.TestCase):
    def test_rank_candidates_by_cost_and_ollama_override(self) -> None:
        specs = [
            ModelCandidateSpec("gemini-2.5-pro", cost_per_1k=0.015, latency_ms=2200, quality_score=0.96),
            ModelCandidateSpec("ollama:qwen2.5-coder:7b", cost_per_1k=0.0001, latency_ms=450, quality_score=0.82),
        ]
        ranked = rank_candidates_by_policy(specs, priority="cost")
        self.assertEqual(ranked[0].model_id, "ollama:qwen2.5-coder:7b")
        resolved = resolve_ollama_model("deepseek-coder:6.7b")
        self.assertTrue(resolved.startswith("ollama:"))
        out = route_chat_turn(
            prompt="oi",
            mode="chat",
            has_tools=False,
            priority="cost",
            candidates=["gemini-2.5-flash", "ollama:qwen2.5-coder:7b"],
            provider_call=lambda m, p, prof: f"{m}:{prof.mode}",
        )
        self.assertEqual(out.model_used, "ollama:qwen2.5-coder:7b")

    def test_skill_dependencies_validation(self) -> None:
        specs = [
            SkillSpec(name="vault_memoria", version="1.1.0", permissions=["read:vault", "write:vault"]),
            SkillSpec(name="wiki_rag", version="1.2.0", dependencies=["vault_memoria", "missing_dep"], permissions=["read:wiki"]),
        ]
        missing = validate_skill_dependencies(specs)
        self.assertEqual(missing, {"wiki_rag": ["missing_dep"]})

    def test_healing_proposal_and_traversal_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "sample.py"
            target.write_text("x = 1\n", encoding="utf-8")
            prop = build_llm_healing_proposal(
                base_dir=base,
                rel_path="sample.py",
                issue_description="Adicionar tipagem e clareza",
                provider_call=lambda m, p, prof: "x: int = 1\n",
            )
            self.assertIn("x: int = 1", prop.proposed_code)
            self.assertIn("sample.py", prop.unified_diff)
            with self.assertRaises(ValueError):
                build_llm_healing_proposal(base_dir=base, rel_path="../outside.py", issue_description="escape")

    def test_proactive_ciso_alerts_with_quiet_hours(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            res = collect_proactive_security_alerts(
                siem_findings=[{"severity": "low", "title": "Scan ruido"}, {"severity": "critical", "title": "Auth falha"}],
                health_targets={"backend_8000": "http://127.0.0.1:8000/health"},
                state_file=state,
                now=datetime(2026, 12, 14, 23, 30, 0),
                probe=lambda url: (True, 200, ""),
            )
            self.assertTrue(res["quiet_hours_active"])
            titles = [a["message"] for a in res["active_alerts"]]
            self.assertIn("Auth falha", titles)
            self.assertNotIn("Scan ruido", titles)


if __name__ == "__main__":
    unittest.main()
