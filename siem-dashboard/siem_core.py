from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Iterable


@dataclass
class SecurityEvent:
    timestamp: str
    source: str
    domain: str
    severity: str
    rule_id: str
    title: str
    raw_log: str
    playbook: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class Incident:
    incident_id: str
    created_at: str
    updated_at: str
    severity: str
    status: str
    title: str
    summary: str
    playbook: list[str] = field(default_factory=list)
    occurrences: int = 1
    events: list[dict] = field(default_factory=list)


PLAYBOOKS: dict[str, list[str]] = {
    "SIEM-001": [
        "Verificar origem (IP/sessao) e cabecalhos de autenticacao.",
        "Bloquear ou revogar token/sessao suspeita se houver repeticao.",
        "Registrar evidencia para auditoria de acesso.",
    ],
    "SIEM-002": [
        "Isolar rota/endpoint alvo e inspecionar payload completo.",
        "Validar sanitizacao de entrada e aplicar mitigacao (exige aprovacao em acoes destrutivas).",
        "Abrir registro de incidente critico para revisao do CISO.",
    ],
    "SIEM-003": [
        "Checar saude do servico, fila/cache e conectividade de rede.",
        "Avaliar impacto em latencia ou perda de telemetria no HUD.",
    ],
    "SIEM-004": [
        "Conferir trilha de auditoria, checklist e conformidade documental/operacional.",
        "Validar autorizacao e registro do responsavel antes de prosseguir.",
    ],
}

RULES_WEB = [
    {
        "rule_id": "SIEM-001",
        "domain": "WEB_SEC",
        "severity": "HIGH",
        "title": "Falha de autenticacao / token invalido",
        "pattern": re.compile(r"\b(401|403)\b|unauthorized|invalid token|auth failed|acesso negado", re.IGNORECASE),
    },
    {
        "rule_id": "SIEM-002",
        "domain": "WEB_SEC",
        "severity": "CRITICAL",
        "title": "Tentativa de injecao ou comando perigoso",
        "pattern": re.compile(r"drop\s+table|union\s+select|\.\./|/etc/passwd|rm\s+-rf|powershell\s+-enc", re.IGNORECASE),
    },
    {
        "rule_id": "SIEM-003",
        "domain": "OPS_HEALTH",
        "severity": "MEDIUM",
        "title": "Erro de servico ou indisponibilidade",
        "pattern": re.compile(r"\b(500|502|503)\b|connection refused|timeout|traceback", re.IGNORECASE),
    },
]

RULES_OPS = [
    {
        "rule_id": "SIEM-004",
        "domain": "OPS_AUDIT",
        "severity": "HIGH",
        "title": "Divergencia ou pendencia em auditoria / conformidade",
        "pattern": re.compile(r"(auditoria pendente|nao conformidade|documentacao vencida|sem autorizacao|divergencia de registro)", re.IGNORECASE),
    },
]

ALL_RULES = RULES_WEB + RULES_OPS
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_iso(ts: str) -> float:
    try:
        return datetime.fromisoformat(ts).timestamp()
    except ValueError:
        return datetime.now(timezone.utc).timestamp()


def analyze_line(line: str, source: str = "stream") -> SecurityEvent | None:
    cleaned = line.strip()
    if not cleaned:
        return None

    for rule in ALL_RULES:
        if rule["pattern"].search(cleaned):
            meta: dict[str, str] = {}
            ip_match = IP_RE.search(cleaned)
            if ip_match:
                meta["ip"] = ip_match.group(0)
            rule_id = rule["rule_id"]

            return SecurityEvent(
                timestamp=now_iso(),
                source=source,
                domain=rule["domain"],
                severity=rule["severity"],
                rule_id=rule_id,
                title=rule["title"],
                raw_log=cleaned[:400],
                playbook=list(PLAYBOOKS.get(rule_id, [])),
                metadata=meta,
            )
    return None


class SiemEngine:
    def __init__(
        self,
        dedup_window_sec: int = 60,
        max_memory_items: int = 500,
        storage_path: str | Path | None = None,
    ) -> None:
        self.dedup_window_sec = max(0, int(dedup_window_sec))
        self.max_memory_items = max(50, int(max_memory_items))
        self.storage_path = Path(storage_path) if storage_path else None
        self.events: list[SecurityEvent] = []
        self.incidents: list[Incident] = []
        self._counter = 0

        if self.storage_path and self.storage_path.exists():
            self._load_from_jsonl(self.storage_path)

    def _load_from_jsonl(self, path: Path) -> None:
        incidents_by_id: dict[str, Incident] = {}
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            if not raw_line.strip():
                continue
            try:
                rec = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            kind = rec.get("kind")
            payload = rec.get("data") or {}
            if kind == "event":
                self.events.append(SecurityEvent(**payload))
            elif kind == "incident":
                inc = Incident(**payload)
                incidents_by_id[inc.incident_id] = inc
                try:
                    num = int(inc.incident_id.split("-")[-1])
                    if num > self._counter:
                        self._counter = num
                except ValueError:
                    pass
        self.incidents = list(incidents_by_id.values())
        self._trim()

    def _persist_record(self, kind: str, data: dict) -> None:
        if not self.storage_path:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"kind": kind, "data": data}, ensure_ascii=False)
        with self.storage_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def _trim(self) -> None:
        if len(self.events) > self.max_memory_items:
            self.events = self.events[-self.max_memory_items:]
        if len(self.incidents) > self.max_memory_items:
            self.incidents = self.incidents[-self.max_memory_items:]

    def ingest_lines(self, lines: Iterable[str], source: str = "file") -> list[SecurityEvent]:
        detected: list[SecurityEvent] = []
        for line in lines:
            ev = analyze_line(line, source=source)
            if ev:
                self.events.append(ev)
                detected.append(ev)
                self._persist_record("event", asdict(ev))
                if ev.severity in {"HIGH", "CRITICAL"}:
                    self._record_incident(ev)
        self._trim()
        return detected

    def _record_incident(self, ev: SecurityEvent) -> None:
        ev_ts = _parse_iso(ev.timestamp)
        ev_ip = ev.metadata.get("ip", "")

        for inc in reversed(self.incidents):
            inc_ts = _parse_iso(inc.updated_at)
            if (ev_ts - inc_ts) > self.dedup_window_sec:
                break
            inc_ip = (inc.events[-1].get("metadata") or {}).get("ip", "") if inc.events else ""
            if inc.title == ev.title and inc.status == "OPEN" and inc_ip == ev_ip:
                inc.occurrences += 1
                inc.updated_at = ev.timestamp
                inc.summary = f"[{ev.source} x{inc.occurrences}] {ev.raw_log[:170]}"
                inc.events.append(asdict(ev))
                if len(inc.events) > 20:
                    inc.events = inc.events[-20:]
                self._persist_record("incident", asdict(inc))
                return

        self._counter += 1
        inc = Incident(
            incident_id=f"INC-{self._counter:04d}",
            created_at=ev.timestamp,
            updated_at=ev.timestamp,
            severity=ev.severity,
            status="OPEN",
            title=ev.title,
            summary=f"[{ev.source}] {ev.raw_log[:180]}",
            playbook=list(ev.playbook),
            occurrences=1,
            events=[asdict(ev)],
        )
        self.incidents.append(inc)
        self._persist_record("incident", asdict(inc))

    def summary(self) -> dict:
        counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for ev in self.events:
            counts[ev.severity] = counts.get(ev.severity, 0) + 1

        return {
            "total_events": len(self.events),
            "total_incidents": len(self.incidents),
            "by_severity": counts,
            "dedup_window_sec": self.dedup_window_sec,
            "recent_events": [asdict(e) for e in self.events[-25:]],
            "incidents": [asdict(i) for i in self.incidents[-15:]],
        }

    def to_json(self) -> str:
        return json.dumps(self.summary(), ensure_ascii=False, indent=2)
