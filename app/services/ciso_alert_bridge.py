from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Callable

from app.services.health_checkin import run_health_checkin


@dataclass
class ProactiveSecurityAlert:
    severity: str
    source: str
    message: str
    timestamp: str
    suppressed_by_quiet_hours: bool = False


def collect_proactive_security_alerts(
    siem_findings: list[dict] | None = None,
    health_targets: dict[str, str] | None = None,
    state_file: Path | str | None = None,
    now: datetime | None = None,
    probe: Callable[[str], tuple[bool, int | None, str]] | None = None,
) -> dict:
    ts = (now or datetime.now()).isoformat(timespec="seconds")
    kwargs = {"state_file": state_file, "now": now}
    if health_targets is not None:
        kwargs["targets"] = health_targets
    if probe is not None:
        kwargs["probe"] = probe
    health_report = run_health_checkin(**kwargs)
    quiet = bool(health_report.get("quiet_hours_active", False))
    alerts: list[dict] = []
    for msg in health_report.get("alerts", []):
        alerts.append(
            asdict(
                ProactiveSecurityAlert(
                    severity="high",
                    source="health_checkin",
                    message=msg,
                    timestamp=ts,
                    suppressed_by_quiet_hours=False,
                )
            )
        )
    for finding in (siem_findings or []):
        sev = str(finding.get("severity", "medium")).lower()
        title = str(finding.get("title") or finding.get("rule") or "Evento SIEM")
        suppress = quiet and sev in ("low", "medium")
        alerts.append(
            asdict(
                ProactiveSecurityAlert(
                    severity=sev,
                    source="siem_ciso",
                    message=title,
                    timestamp=ts,
                    suppressed_by_quiet_hours=suppress,
                )
            )
        )
    active_alerts = [a for a in alerts if not a["suppressed_by_quiet_hours"]]
    return {
        "quiet_hours_active": quiet,
        "total_events": len(alerts),
        "active_alerts": active_alerts,
        "all_alerts": alerts,
    }
