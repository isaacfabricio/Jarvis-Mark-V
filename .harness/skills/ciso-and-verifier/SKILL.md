---
name: ciso-and-verifier
description: Executa diagnosticos CISO assinados e fluxos verificados em 5 etapas no J.A.R.V.I.S. Mark V.
---

# CISO & Research Verifier Skill

1. **PLAN:** defina o objetivo, escopo (`ports`, `urls`, `topic`, `focus`) e criterio de verificacao.
2. **INVESTIGATE:** colete evidencias via `CisoToolkit` (`SIEM`, `pentest-lab`, `post-quantum-crypto`) ou inspecao de codigo/testes.
3. **REVIEW:** filtre falsos positivos e valide requisitos de autenticacao, CORS e limites de caminho.
4. **WRITE:** aplique mudancas modulares ou gere o pacote assinado via `/api/ciso/diagnostic-bundle` com `Authorization: Bearer <JARVIS_TOKEN>`.
5. **VERIFY:** confirme transicoes de estado (`REQUESTED -> EXECUTED -> VERIFIED`), assinatura e saida de `py_compile` + `unittest`.
