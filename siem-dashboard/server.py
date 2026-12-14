from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from siem_core import SiemEngine

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_LOG = BASE_DIR / "sample_logs.txt"
HOST = os.getenv("SIEM_HOST", "127.0.0.1")
PORT = int(os.getenv("SIEM_PORT", "8085"))
DEDUP_WINDOW_SEC = int(os.getenv("SIEM_DEDUP_WINDOW_SEC", "60"))
STORAGE_FILE = os.getenv("SIEM_STORAGE_FILE", "")

engine = SiemEngine(
    dedup_window_sec=DEDUP_WINDOW_SEC,
    storage_path=STORAGE_FILE or None,
)
if SAMPLE_LOG.exists() and not engine.events:
    engine.ingest_lines(SAMPLE_LOG.read_text(encoding="utf-8").splitlines(), source="sample_logs.txt")

HTML_PAGE = """<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>SIEM Dashboard — CISO Monitor</title>
  <style>
    body { font-family: Consolas, monospace; background: #0b0f19; color: #e7edf5; margin: 0; padding: 20px; }
    .grid { display: grid; grid-template-columns: repeat(3, minmax(160px, 1fr)); gap: 12px; margin-bottom: 18px; }
    .card { background: #111827; border: 1px solid rgba(255,255,255,.08); border-radius: 8px; padding: 14px; }
    .card b { display: block; font-size: 22px; color: #06b6d4; margin-top: 6px; }
    .ev { background: #0d1422; border-left: 3px solid #06b6d4; padding: 8px 10px; margin-bottom: 8px; border-radius: 4px; font-size: 12px; }
    .ev.CRITICAL { border-color: #ef4444; }
    .ev.HIGH { border-color: #f59e0b; }
    textarea { width: 100%; height: 75px; background: #070b13; color: #e7edf5; border: 1px solid #263244; border-radius: 6px; padding: 8px; }
    button { margin-top: 8px; padding: 8px 14px; background: #0891b2; color: #031c24; border: 0; border-radius: 6px; font-weight: 700; cursor: pointer; }
  </style>
</head>
<body>
  <h1>SIEM DASHBOARD // CISO TELEMETRY</h1>
  <div class="grid" id="metrics"></div>
  <h3>Ingerir linha de log</h3>
  <textarea id="logInput" placeholder="Cole uma linha de log aqui..."></textarea><br />
  <button onclick="sendLog()">Analisar Log</button>
  <h3>Eventos Detectados</h3>
  <div id="events"></div>
  <script>
    async function loadSummary() {
      const res = await fetch('/api/summary');
      const data = await res.json();
      document.getElementById('metrics').innerHTML = `
        <div class="card"><span>EVENTOS</span><b>${data.total_events}</b></div>
        <div class="card"><span>INCIDENTES</span><b>${data.total_incidents}</b></div>
        <div class="card"><span>CRÍTICOS / ALTOS</span><b>${data.by_severity.CRITICAL || 0} / ${data.by_severity.HIGH || 0}</b></div>
      `;
      document.getElementById('events').innerHTML = (data.recent_events || []).slice().reverse().map(e => `
        <div class="ev ${e.severity}">[${e.severity}] <b>${e.title}</b> (${e.rule_id}) — ${e.raw_log}</div>
      `).join('') || '<p>Nenhum evento ainda.</p>';
    }
    async function sendLog() {
      const el = document.getElementById('logInput');
      if (!el.value.trim()) return;
      await fetch('/api/ingest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lines: el.value.split('\\n'), source: 'manual-ui' })
      });
      el.value = '';
      loadSummary();
    }
    loadSummary();
    setInterval(loadSummary, 4000);
  </script>
</body>
</html>
"""


class SiemHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            self._send_json({"status": "ok", "service": "siem-dashboard", "events": len(engine.events)})
            return
        if path == "/api/summary":
            self._send_json(engine.summary())
            return
        body = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path != "/api/ingest":
            self._send_json({"error": "not found"}, 404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json({"error": "invalid json"}, 400)
            return
        lines = data.get("lines") or ([data["line"]] if data.get("line") else [])
        source = str(data.get("source") or "api")
        detected = engine.ingest_lines(lines, source=source)
        self._send_json({"ingested_alerts": len(detected), "summary": engine.summary()})

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), SiemHandler)
    print(f"SIEM Dashboard rodando em http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
