# Arquitetura SIEM + J.A.R.V.I.S. Mark V

## Fluxo de Telemetria e Resposta
1. **Fontes de Log / Eventos:** middlewares HTTP (`401`/`403`), rotas do backend (`cerebro_api.py` / servico Node) ou entrada manual enviam logs para `POST /api/ingest` em `http://127.0.0.1:8085`.
2. **Motor SIEM (`siem_core.py`):** avalia as regras (`RULES_WEB` e `RULES_OPS`), extrai metadados (como IP), anexa o `playbook` recomendado do agente **CISO**, deduplica incidentes abertos dentro da janela configurada (`SIEM_DEDUP_WINDOW_SEC`, padrao `60s`) e grava em `JSONL` quando `SIEM_STORAGE_FILE` e definido.
3. **Integracao com J.A.R.V.I.S. (`siem_integration.py` / `siemClient.js`):** incidentes `HIGH` e `CRITICAL` podem emitir notificacoes no WebSocket (`/ws`) e registrar tarefas em `POST /api/tasks` com `X-Jarvis-Token` (marcando `requer_aprovacao: true` para `CRITICAL`).
4. **Consulta e Saude:** `GET /health` verifica disponibilidade do SIEM e `GET /api/summary` (ou `/api/ciso/siem-summary` no backend) fornece o estado consolidado para o agente **CISO** e o HUD.

## Variaveis de Ambiente Principais
- `SIEM_HOST` (padrao `127.0.0.1`)
- `SIEM_PORT` (padrao `8085`)
- `SIEM_DEDUP_WINDOW_SEC` (padrao `60`)
- `SIEM_STORAGE_FILE` (opcional; ex.: `siem-dashboard/data/events.jsonl`)
- `JARVIS_API_URL` (padrao `http://127.0.0.1:8000`)
- `JARVIS_TOKEN` (token de autenticacao do backend/HUD)
