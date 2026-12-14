# J.A.R.V.I.S. Mark V ? Session Brief

## Estado Atual
- Backend FastAPI (`cerebro_api.py`) com rota protegida `POST /api/ciso/diagnostic-bundle` (`JARVIS_TOKEN` via `hmac.compare_digest`) e CORS restrito (`_allowed_cors_origins()` / `JARVIS_CORS_ORIGINS`).
- Loader de `secure_web_framework` (`secure-web-framework/__init__.py`) registrado de forma deterministica via `importlib.util`.
- `app/services/self_healing_service.py` com `_normalize_rel_path` validando `is_relative_to(base_resolved)` e bloqueando caminhos absolutos/escape.
- Suite unitaria em `tests/` cobrindo CISO tools, rota CISO, knowledge curator, research verifier, security packages, SIEM e hardening.

## Proximos Passos Candidatos
1. Criar modulo leve de check-in de saude (`/health` em `8000` e `8085`) com janela de silencio (`quiet hours`).
2. Adicionar seletor de parametros por modo de tarefa (auditoria, codigo, pesquisa, chat) e fallback entre modelos/cotas.
3. Auditar middlewares, rate limit e validacao de entrada nas demais rotas de `cerebro_api.py`.
