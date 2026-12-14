from __future__ import annotations

import os
from typing import Any, Callable, Coroutine
from fastapi import FastAPI, Request
import httpx

SIEM_URL = os.getenv("SIEM_URL", "http://127.0.0.1:8085").rstrip("/")
JARVIS_API_URL = os.getenv("JARVIS_API_URL", "http://127.0.0.1:8000").rstrip("/")
JARVIS_TOKEN = os.getenv("JARVIS_TOKEN", "")

BroadcastFn = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class FastApiSiemClient:
    def __init__(
        self,
        siem_url: str = SIEM_URL,
        jarvis_api_url: str = JARVIS_API_URL,
        jarvis_token: str = JARVIS_TOKEN,
        broadcast_ws: BroadcastFn | None = None,
    ) -> None:
        self.siem_url = siem_url
        self.jarvis_api_url = jarvis_api_url
        self.jarvis_token = jarvis_token
        self.broadcast_ws = broadcast_ws

    async def ingest_log(
        self,
        line: str,
        source: str = "fastapi-core",
        notify_hud: bool = True,
    ) -> dict[str, Any]:
        payload = {"line": line, "source": source}
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.post(f"{self.siem_url}/api/ingest", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            return {"ok": False, "error": str(exc)}

        alerts_count = int(data.get("ingested_alerts") or 0)
        incidents = data.get("summary", {}).get("incidents", [])
        new_incidents = incidents[-alerts_count:] if alerts_count > 0 else []

        if notify_hud:
            for inc in new_incidents:
                if inc.get("severity") in {"HIGH", "CRITICAL"}:
                    await self._publish_incident_to_jarvis(inc)

        return {"ok": True, "siem": data}

    async def get_summary(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.siem_url}/api/summary")
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPError as exc:
            return {"error": str(exc), "total_events": 0, "total_incidents": 0}

    async def _publish_incident_to_jarvis(self, incident: dict[str, Any]) -> None:
        severity = incident.get("severity", "HIGH")
        title = incident.get("title", "Alerta de Segurança")
        summary_txt = incident.get("summary", "")

        if self.broadcast_ws:
            await self.broadcast_ws({
                "type": "jarvis",
                "log": f"[CISO · SIEM {severity}] {title} — {summary_txt}",
            })

        if self.jarvis_token:
            task_payload = {
                "titulo": f"[{severity}] {title}",
                "responsavel": "CISO",
                "departamento": "segurança & compliance",
                "entrega": "Diagnóstico de incidente e mitigação",
                "proximo_passo": "Avaliar evento no SIEM Dashboard",
                "requer_aprovacao": severity == "CRITICAL",
            }
            headers = {"X-Jarvis-Token": self.jarvis_token}
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    await client.post(
                        f"{self.jarvis_api_url}/api/tasks",
                        json=task_payload,
                        headers=headers,
                    )
            except httpx.HTTPError:
                pass


def attach_siem_to_app(
    app: FastAPI,
    broadcast_ws: BroadcastFn | None = None,
) -> FastApiSiemClient:
    client = FastApiSiemClient(broadcast_ws=broadcast_ws)
    app.state.siem_client = client

    @app.middleware("http")
    async def audit_unauthorized_responses(request: Request, call_next):
        response = await call_next(request)
        if response.status_code in {401, 403}:
            client_ip = request.client.host if request.client else "0.0.0.0"
            await client.ingest_log(
                f"{response.status_code} Unauthorized/Forbidden from {client_ip} on {request.url.path}",
                source="fastapi-middleware",
            )
        return response

    @app.get("/api/ciso/siem-summary")
    async def ciso_siem_summary():
        return await client.get_summary()

    return client
