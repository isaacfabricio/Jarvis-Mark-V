from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_verifier import ExecutionState, ResearchStage, VerifiedResearchSession  # noqa: E402


class ResearchVerifierTests(unittest.TestCase):
    def test_five_stage_flow_and_execution_states(self) -> None:
        session = VerifiedResearchSession(topic="Auditoria local SIEM + CISO")
        session.set_plan(
            ["Checar /health do SIEM", "Validar integridade de pacote assinado"],
            acceptance_criteria=["Endpoint responde 200", "Zero lacunas abertas"],
        )
        self.assertEqual(session.stage, ResearchStage.PLAN)

        act = session.request_action("check_siem_health", target="http://127.0.0.1:8085/health", action_id="a1")
        self.assertEqual(act.state, ExecutionState.REQUESTED)

        session.record_execution("a1", ok=True, output_summary="HTTP 200 ok", evidence={"status": "ok"})
        self.assertEqual(session.actions["a1"].state, ExecutionState.EXECUTED)

        session.add_finding("Servico SIEM ativo e saudavel.", source="http://127.0.0.1:8085/health", action_id="a1", confidence="high")
        self.assertEqual(session.stage, ResearchStage.INVESTIGATE)

        session.review_gaps(["Confirmar retencao de logs"])
        self.assertEqual(session.stage, ResearchStage.REVIEW)
        session.write_report("SIEM operacional com evidencias coletadas.")
        self.assertEqual(session.stage, ResearchStage.WRITE)

        # Bloqueia verificacao enquanto ha lacuna e acao ainda nao verificada
        passed_blocked, reasons = session.run_verification()
        self.assertFalse(passed_blocked)
        self.assertEqual(len(reasons), 2)

        # Resolve lacuna e verifica acao executada
        session.review_gaps([])
        session.verify_action("a1", note="Resposta JSON validada manualmente")
        self.assertEqual(session.actions["a1"].state, ExecutionState.VERIFIED)

        passed_ok, reasons_ok = session.run_verification()
        self.assertTrue(passed_ok)
        self.assertEqual(reasons_ok, [])
        self.assertEqual(session.stage, ResearchStage.VERIFY)

    def test_cannot_verify_action_without_execution(self) -> None:
        session = VerifiedResearchSession(topic="Teste bloqueio")
        session.request_action("scan_local", action_id="a2")
        with self.assertRaises(ValueError):
            session.verify_action("a2")


if __name__ == "__main__":
    unittest.main()
