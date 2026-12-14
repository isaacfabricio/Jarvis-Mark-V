const SIEM_URL = (process.env.SIEM_URL || 'http://127.0.0.1:8085').replace(/\/+$/, '');
const JARVIS_API_URL = (process.env.JARVIS_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
const JARVIS_TOKEN = process.env.JARVIS_TOKEN || '';

export class NodeSiemClient {
  constructor({
    siemUrl = SIEM_URL,
    jarvisApiUrl = JARVIS_API_URL,
    jarvisToken = JARVIS_TOKEN,
    broadcastWs = null,
  } = {}) {
    this.siemUrl = siemUrl;
    this.jarvisApiUrl = jarvisApiUrl;
    this.jarvisToken = jarvisToken;
    this.broadcastWs = broadcastWs;
  }

  async ingestLog(line, source = 'node-express', notifyHud = true) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 3000);
    try {
      const res = await fetch(`${this.siemUrl}/api/ingest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ line, source }),
        signal: controller.signal,
      });
      if (!res.ok) return { ok: false, error: `HTTP ${res.status}` };
      const data = await res.json();

      const alertsCount = Number(data.ingested_alerts || 0);
      const incidents = data?.summary?.incidents || [];
      const newIncidents = alertsCount > 0 ? incidents.slice(-alertsCount) : [];

      if (notifyHud) {
        for (const inc of newIncidents) {
          if (inc.severity === 'HIGH' || inc.severity === 'CRITICAL') {
            await this.publishIncidentToJarvis(inc);
          }
        }
      }
      return { ok: true, siem: data };
    } catch (err) {
      return { ok: false, error: err.message };
    } finally {
      clearTimeout(timer);
    }
  }

  async getSummary() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 3000);
    try {
      const res = await fetch(`${this.siemUrl}/api/summary`, { signal: controller.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (err) {
      return { error: err.message, total_events: 0, total_incidents: 0 };
    } finally {
      clearTimeout(timer);
    }
  }

  async publishIncidentToJarvis(incident) {
    const severity = incident.severity || 'HIGH';
    const title = incident.title || 'Alerta de Segurança';
    const summaryTxt = incident.summary || '';

    if (typeof this.broadcastWs === 'function') {
      this.broadcastWs({
        type: 'jarvis',
        log: `[CISO · SIEM ${severity}] ${title} — ${summaryTxt}`,
      });
    }

    if (this.jarvisToken) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 3000);
      try {
        await fetch(`${this.jarvisApiUrl}/api/tasks`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Jarvis-Token': this.jarvisToken,
          },
          body: JSON.stringify({
            titulo: `[${severity}] ${title}`,
            responsavel: 'CISO',
            departamento: 'segurança & compliance',
            entrega: 'Diagnóstico de incidente e mitigação',
            proximo_passo: 'Avaliar evento no SIEM Dashboard',
            requer_aprovacao: severity === 'CRITICAL',
          }),
          signal: controller.signal,
        });
      } catch {
        // Falha pontual no envio de tarefa não interrompe o fluxo principal
      } finally {
        clearTimeout(timer);
      }
    }
  }
}

export function attachSiemToExpress(app, { broadcastWs = null } = {}) {
  const client = new NodeSiemClient({ broadcastWs });
  app.locals.siemClient = client;

  app.use((req, res, next) => {
    res.on('finish', () => {
      if (res.statusCode === 401 || res.statusCode === 403) {
        const ip = req.ip || req.socket?.remoteAddress || '0.0.0.0';
        void client.ingestLog(
          `${res.statusCode} Unauthorized/Forbidden from ${ip} on ${req.originalUrl || req.url}`,
          'express-middleware'
        );
      }
    });
    next();
  });

  app.get('/api/ciso/siem-summary', async (_req, res) => {
    const summary = await client.getSummary();
    res.json(summary);
  });

  return client;
}
