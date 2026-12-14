from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any
from uuid import uuid4


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ResearchStage(str, Enum):
    PLAN = "PLAN"
    INVESTIGATE = "INVESTIGATE"
    REVIEW = "REVIEW"
    WRITE = "WRITE"
    VERIFY = "VERIFY"


class ExecutionState(str, Enum):
    REQUESTED = "REQUESTED"
    EXECUTED = "EXECUTED"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"


_STAGE_ORDER: tuple[ResearchStage, ...] = (
    ResearchStage.PLAN,
    ResearchStage.INVESTIGATE,
    ResearchStage.REVIEW,
    ResearchStage.WRITE,
    ResearchStage.VERIFY,
)


@dataclass
class ExecutionRecord:
    action_id: str
    action_name: str
    target: str = ""
    state: ExecutionState = ExecutionState.REQUESTED
    requested_at: str = field(default_factory=_utc_now)
    executed_at: str | None = None
    verified_at: str | None = None
    output_summary: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def mark_executed(self, output_summary: str = "", evidence: dict[str, Any] | None = None) -> None:
        self.state = ExecutionState.EXECUTED
        self.executed_at = _utc_now()
        self.output_summary = output_summary
        if evidence:
            self.evidence.update(evidence)
        self.error = ""

    def mark_verified(self, verification_note: str = "", evidence: dict[str, Any] | None = None) -> None:
        if self.state != ExecutionState.EXECUTED:
            raise ValueError(f"Acao '{self.action_name}' precisa estar em EXECUTED antes de ir para VERIFIED (atual: {self.state.value}).")
        self.state = ExecutionState.VERIFIED
        self.verified_at = _utc_now()
        if verification_note:
            self.evidence["verification_note"] = verification_note
        if evidence:
            self.evidence.update(evidence)

    def mark_failed(self, error: str, evidence: dict[str, Any] | None = None) -> None:
        self.state = ExecutionState.FAILED
        self.error = error
        if evidence:
            self.evidence.update(evidence)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "action_name": self.action_name,
            "target": self.target,
            "state": self.state.value,
            "requested_at": self.requested_at,
            "executed_at": self.executed_at,
            "verified_at": self.verified_at,
            "output_summary": self.output_summary,
            "evidence": self.evidence,
            "error": self.error,
        }


@dataclass
class VerifiedResearchSession:
    topic: str
    session_id: str = field(default_factory=lambda: uuid4().hex[:12])
    created_at: str = field(default_factory=_utc_now)
    stage: ResearchStage = ResearchStage.PLAN
    plan_notes: list[str] = field(default_factory=list)
    acceptance_criteria: list[str] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    draft_report: str = ""
    verified: bool = False
    verification_notes: list[str] = field(default_factory=list)
    actions: dict[str, ExecutionRecord] = field(default_factory=dict)

    def _advance_to(self, target_stage: ResearchStage) -> None:
        cur_idx = _STAGE_ORDER.index(self.stage)
        tgt_idx = _STAGE_ORDER.index(target_stage)
        if tgt_idx > cur_idx:
            self.stage = target_stage

    def request_action(self, action_name: str, target: str = "", *, action_id: str | None = None) -> ExecutionRecord:
        aid = action_id or f"act-{len(self.actions) + 1:03d}"
        rec = ExecutionRecord(action_id=aid, action_name=action_name, target=target)
        self.actions[aid] = rec
        return rec

    def record_execution(
        self,
        action_id: str,
        *,
        ok: bool,
        output_summary: str = "",
        error: str = "",
        evidence: dict[str, Any] | None = None,
    ) -> ExecutionRecord:
        if action_id not in self.actions:
            raise KeyError(f"Acao '{action_id}' nao registrada na sessao.")
        rec = self.actions[action_id]
        if ok:
            rec.mark_executed(output_summary=output_summary, evidence=evidence)
        else:
            rec.mark_failed(error=error or "Falha na execucao da acao", evidence=evidence)
        return rec

    def verify_action(self, action_id: str, note: str = "", evidence: dict[str, Any] | None = None) -> ExecutionRecord:
        if action_id not in self.actions:
            raise KeyError(f"Acao '{action_id}' nao registrada na sessao.")
        rec = self.actions[action_id]
        rec.mark_verified(verification_note=note, evidence=evidence)
        return rec

    def set_plan(self, notes: list[str], acceptance_criteria: list[str] | None = None) -> None:
        self._advance_to(ResearchStage.PLAN)
        self.plan_notes = list(notes)
        if acceptance_criteria is not None:
            self.acceptance_criteria = list(acceptance_criteria)

    def add_finding(self, claim: str, source: str, *, action_id: str | None = None, confidence: str = "medium") -> None:
        self._advance_to(ResearchStage.INVESTIGATE)
        action_state = self.actions[action_id].state.value if action_id and action_id in self.actions else None
        self.findings.append(
            {
                "claim": claim,
                "source": source,
                "action_id": action_id,
                "action_state": action_state,
                "confidence": confidence,
                "recorded_at": _utc_now(),
            }
        )

    def review_gaps(self, gaps: list[str]) -> None:
        self._advance_to(ResearchStage.REVIEW)
        self.gaps = [g.strip() for g in gaps if g and g.strip()]

    def write_report(self, report_text: str) -> None:
        self._advance_to(ResearchStage.WRITE)
        self.draft_report = report_text.strip()

    def run_verification(self, *, require_all_actions_verified: bool = True, note: str = "") -> tuple[bool, list[str]]:
        self._advance_to(ResearchStage.VERIFY)
        reasons: list[str] = []

        if not self.findings:
            reasons.append("Nenhuma evidencia registrada em INVESTIGATE.")
        if not self.draft_report:
            reasons.append("Relatorio/sintese ainda nao redigido em WRITE.")
        if self.gaps:
            reasons.append(f"Existem {len(self.gaps)} lacuna(s) aberta(s) em REVIEW.")

        if require_all_actions_verified:
            unverified = [
                rec.action_id
                for rec in self.actions.values()
                if rec.state != ExecutionState.VERIFIED
            ]
            if unverified:
                reasons.append(f"Acoes nao verificadas (estado != VERIFIED): {', '.join(unverified)}.")

        self.verified = len(reasons) == 0
        status_msg = "VERIFIED_OK" if self.verified else "VERIFICATION_BLOCKED"
        detail = f"{status_msg}: {note}".strip(": ")
        self.verification_notes.append({"timestamp": _utc_now(), "passed": self.verified, "detail": detail, "reasons": reasons})
        return self.verified, reasons

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "topic": self.topic,
            "created_at": self.created_at,
            "stage": self.stage.value,
            "verified": self.verified,
            "plan_notes": self.plan_notes,
            "acceptance_criteria": self.acceptance_criteria,
            "findings": self.findings,
            "gaps": self.gaps,
            "draft_report": self.draft_report,
            "verification_notes": self.verification_notes,
            "actions": {k: v.to_dict() for k, v in self.actions.items()},
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
