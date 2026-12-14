from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

from app.services.health_checkin import run_health_checkin
from app.services.model_routing import get_task_profile

SKILL_SPEC = {
    "name": "system_status",
    "version": "1.0.0",
    "description": "Consolida status de saude dos servicos locais e perfil de roteamento de modelos.",
    "dependencies": ["health_checkin", "model_routing"],
    "permissions": ["read:health", "read:routing"],
}


def collect_system_status(
    mode: str = "auditoria",
    targets: dict[str, str] | None = None,
    state_file: Path | str | None = None,
    now: datetime | None = None,
    probe: Callable[[str], tuple[bool, int | None, str]] | None = None,
) -> dict:
    profile = get_task_profile(mode)
    kwargs = {"state_file": state_file, "now": now}
    if targets is not None:
        kwargs["targets"] = targets
    if probe is not None:
        kwargs["probe"] = probe

    health = run_health_checkin(**kwargs)
    return {
        "skill": SKILL_SPEC["name"],
        "version": SKILL_SPEC["version"],
        "permissions": SKILL_SPEC["permissions"],
        "profile": {
            "mode": profile.mode,
            "temperature": profile.temperature,
            "top_p": profile.top_p,
            "max_tokens": profile.max_tokens,
        },
        "health": {
            "quiet_hours_active": health["quiet_hours_active"],
            "alerts": health["alerts"],
            "services": health["services"],
        },
    }
