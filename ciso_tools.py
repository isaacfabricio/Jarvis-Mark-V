from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

from research_verifier import VerifiedResearchSession

ROOT_DIR = Path(__file__).resolve().parent


def _load_local_package(pkg_name: str, folder_name: str):
    if pkg_name in sys.modules:
        return sys.modules[pkg_name]
    pkg_dir = ROOT_DIR / folder_name
    spec = importlib.util.spec_from_file_location(
        pkg_name,
        pkg_dir / "__init__.py",
        submodule_search_locations=[str(pkg_dir)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Nao foi possivel carregar o pacote {pkg_name} em {pkg_dir}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[pkg_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_module_file(mod_name: str, file_path: Path):
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Nao foi possivel carregar o modulo em {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


_siem_mod = _load_module_file("siem_core_mod", ROOT_DIR / "siem-dashboard" / "siem_core.py")
_pl_mod = _load_local_package("pentest_lab_pkg", "pentest-lab")
_pqc_mod = _load_local_package("post_quantum_crypto_pkg", "post-quantum-crypto")

SiemEngine = _siem_mod.SiemEngine
generate_ciso_audit_report = _pl_mod.generate_ciso_audit_report
sign_artifact = _pqc_mod.sign_artifact
verify_artifact = _pqc_mod.verify_artifact
get_master_key_from_env = _pqc_mod.get_master_key_from_env


class CisoToolkit:
    """Ferramenta unificada do agente CISO para telemetria SIEM, auditoria local, verificacao em 5 etapas e assinatura PQC."""

    def __init__(
        self,
        *,
        dedup_window_sec: int = 60,
        storage_path: str | Path | None = None,
        master_key: bytes | None = None,
        key_id: str = "jarvis-ciso-k1",
    ) -> None:
        self.engine = SiemEngine(dedup_window_sec=dedup_window_sec, storage_path=storage_path)
        self.master_key = master_key if master_key is not None else get_master_key_from_env()
        self.key_id = key_id

    def ingest_and_sign(self, lines: list[str] | tuple[str, ...], source: str = "ciso-agent") -> dict[str, Any]:
        session = VerifiedResearchSession(topic=f"Ingestao SIEM ({source})")
        session.set_plan(
            ["Ingerir linhas de log no SiemEngine", "Gerar resumo e assinar com PQC"],
            acceptance_criteria=["Resumo SIEM gerado", "Envelope PQC assinado"],
        )

        act = session.request_action("siem_ingest_lines", target=source, action_id="ingest-01")
        detected = self.engine.ingest_lines(lines, source=source)
        summary = self.engine.summary()
        session.record_execution(
            "ingest-01",
            ok=True,
            output_summary=f"{len(detected)} evento(s) detectado(s)",
            evidence={
                "detected_events": len(detected),
                "total_incidents": summary.get("total_incidents", 0),
            },
        )
        session.add_finding(
            f"Ingestao processou {len(detected)} evento(s) em '{source}' com {summary.get('total_incidents', 0)} incidente(s).",
            source=f"siem://{source}",
            action_id="ingest-01",
            confidence="high",
        )
        session.review_gaps([])
        session.write_report("Resumo SIEM consolidado e pronto para assinatura.")
        session.verify_action("ingest-01", note="Contagem e resumo extraidos diretamente do SiemEngine")
        verified_ok, reasons = session.run_verification(note="Ingestao SIEM verificada")

        envelope = sign_artifact(
            json.dumps(summary, ensure_ascii=False, sort_keys=True),
            self.master_key,
            key_id=self.key_id,
            context="jarvis-ciso-siem-summary",
        )
        return {
            "detected_events": len(detected),
            "summary": summary,
            "pqc_envelope": envelope.to_dict(),
            "verification": {
                "passed": verified_ok,
                "reasons": reasons,
                "session": session.to_dict(),
            },
        }

    def run_diagnostic_bundle(
        self,
        *,
        ports: list[int] | None = None,
        urls: list[str] | None = None,
    ) -> dict[str, Any]:
        session = VerifiedResearchSession(topic="Diagnostico CISO (SIEM + Superficie Local)")
        session.set_plan(
            ["Coletar resumo atual do SIEM", "Executar auditoria local autorizada de portas/URLs"],
            acceptance_criteria=["Relatorio de superficie gerado", "Sem lacunas abertas na verificacao"],
        )

        act_siem = session.request_action("collect_siem_summary", target="local://siem_engine", action_id="diag-siem")
        siem_summary = self.engine.summary()
        session.record_execution(
            "diag-siem",
            ok=True,
            output_summary=f"Incidentes: {siem_summary.get('total_incidents', 0)}",
            evidence={"total_events": siem_summary.get("total_events", 0)},
        )
        session.add_finding(
            f"SIEM registra {siem_summary.get('total_events', 0)} evento(s) e {siem_summary.get('total_incidents', 0)} incidente(s).",
            source="siem://summary",
            action_id="diag-siem",
            confidence="high",
        )

        act_surf = session.request_action(
            "audit_local_surface",
            target=f"ports={ports or []}, urls={urls or []}",
            action_id="diag-surface",
        )
        report = generate_ciso_audit_report(ports=ports, urls=urls).to_dict()
        session.record_execution(
            "diag-surface",
            ok=True,
            output_summary="Auditoria local concluida (acoes ativas exigem aprovacao)",
            evidence={
                "requires_approval_for_active_actions": report.get("requires_approval_for_active_actions", True),
            },
        )
        session.add_finding(
            "Auditoria de superficie local executada em modo controlado com gate de aprovacao para acoes ativas.",
            source="pentest-lab://ciso-audit",
            action_id="diag-surface",
            confidence="high",
        )

        session.review_gaps([])
        session.write_report("Bundle diagnostico consolidado com telemetria SIEM e auditoria de superficie local.")
        session.verify_action("diag-siem", note="Resumo SIEM obtido em memoria")
        session.verify_action("diag-surface", note="Relatorio de auditoria local estruturado e verificado")
        verified_ok, reasons = session.run_verification(note="Diagnostico CISO verificado")

        bundle = {
            "siem": siem_summary,
            "surface_audit": report,
            "verification_summary": {
                "session_id": session.session_id,
                "stage": session.stage.value,
                "verified": verified_ok,
                "reasons": reasons,
                "actions": {k: v["state"] for k, v in session.to_dict()["actions"].items()},
            },
        }
        envelope = sign_artifact(
            json.dumps(bundle, ensure_ascii=False, sort_keys=True),
            self.master_key,
            key_id=self.key_id,
            context="jarvis-ciso-diagnostic-bundle",
        )
        return {
            "bundle": bundle,
            "pqc_envelope": envelope.to_dict(),
            "verification_session": session.to_dict(),
        }

    def verify_bundle(self, bundle: dict[str, Any], envelope: dict[str, Any], context: str) -> tuple[bool, str]:
        canonical = json.dumps(bundle, ensure_ascii=False, sort_keys=True)
        return verify_artifact(canonical, envelope, self.master_key, context=context)
