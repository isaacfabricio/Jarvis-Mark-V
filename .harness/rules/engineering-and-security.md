# Regras de Engenharia e Seguranca ? J.A.R.V.I.S. Mark V

- **Escopo minimo:** altere apenas o necessario para resolver o pedido; nao adicione dependencias pesadas sem justificativa.
- **CORS e Auth:** nunca use `allow_origins=["*"]` com credenciais; use `_allowed_cors_origins()` / `JARVIS_CORS_ORIGINS` e valide `JARVIS_TOKEN` com `hmac.compare_digest`.
- **Caminhos de arquivo:** todo caminho relativo manipulado por rotinas de self-healing/arquivos deve passar por `_normalize_rel_path` (`resolve()` + `is_relative_to(base_resolved)`).
- **Segredos e codigo:** nunca deixe chaves, tokens ou comandos de shell soltos dentro de arquivos `.py`.
- **Verificacao obrigatoria:** rode `py_compile` e `unittest` apos modificar codigo ou testes antes de declarar concluido.
