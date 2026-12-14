from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, time
import json
from pathlib import Path
from typing import Callable
from urllib.error import URLError
from urllib.request import urlopen


@dataclass
class ServiceHealthState:
    name: str
    url: str
    healthy: bool
    status_code: int | None
    last_checked: str
    error: str = ""


def _in_quiet_hours(now_t: time, start_t: time, end_t: time) -> bool:
    if start_t == end_t:
        return False
    if start_t < end_t:
        return start_t <= now_t < end_t
    return now_t >= start_t or now_t < end_t


def _default_probe(url: str, timeout: float = 1.5) -> tuple[bool, int | None, str]:
    try:
        with urlopen(url, timeout=timeout) as resp:
            code = getattr(resp, "status", 200)
            ok = 200 <= int(code) < 500
            return ok, int(code), ""
    except URLError as exc:
        return False, None, str(exc.reason)
    except Exception as exc:
        return False, None, str(exc)


def run_health_checkin(
    targets: dict[str, str] | None = None,
    state_file: Path | str | None = None,
    quiet_start: str = "22:00",
    quiet_end: str = "06:00",
    now: datetime | None = None,
    probe: Callable[[str], tuple[bool, int | None, str]] = _default_probe,
) -> dict:
    endpoints = targets or {
        "backend_8000": "http://127.0.0.1:8000/health",
        "siem_8085": "http://127.0.0.1:8085/health",
    }
    current_dt = now or datetime.now()
    q_start = time.fromisoformat(quiet_start)
    q_end = time.fromisoformat(quiet_end)
    quiet_active = _in_quiet_hours(current_dt.time(), q_start, q_end)

    state_path = Path(state_file) if state_file else (Path(".harness") / "health_state.json")
    previous: dict[str, dict] = {}
    if state_path.exists():
        try:
            previous = json.loads(state_path.read_text(encoding="utf-8")).get("services", {})
        except Exception:
            previous = {}

    services_out: dict[str, dict] = {}
    alerts: list[str] = []
    suppressed_alerts: list[str] = []

    for name, url in endpoints.items():
        ok, code, err = probe(url)
        prev_ok = previous.get(name, {}).get("healthy")
        changed = prev_ok is not None and prev_ok != ok
        item = ServiceHealthState(
            name=name,
            url=url,
            healthy=ok,
            status_code=code,
            last_checked=current_dt.isoformat(timespec="seconds"),
            error=err,
        )
        services_out[name] = asdict(item)

        if not ok or changed:
            msg = f"{name} ({url}) -> healthy={ok} code={code} err={err}"
            if quiet_active and ok:
                suppressed_alerts.append(msg)
            else:
                alerts.append(msg)

    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": current_dt.isoformat(timespec="seconds"),
        "quiet_hours_active": quiet_active,
        "services": services_out,
    }
    state_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "quiet_hours_active": quiet_active,
        "alerts": alerts,
        "suppressed_alerts": suppressed_alerts,
        "services": services_out,
        "state_file": str(state_path),
    }
