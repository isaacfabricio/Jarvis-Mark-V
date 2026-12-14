---
name: guard-and-evidence
description: Bloqueia edicoes fora do escopo, exige confirmacao para acoes destrutivas e obriga evidencia nos testes antes de concluir.
---

# Guard & Evidence Skill

1. **Escopo Travado:** restrinja alteracoes aos arquivos necessarios e valide caminhos relativos com `_normalize_rel_path` (`is_relative_to(base_resolved)`).
2. **Guarda Destrutiva:** nunca execute comandos destrutivos (`rm -rf`, limpeza ampla, sobrescrita fora do escopo ou alteracao de credenciais/rotas criticas) sem confirmacao explicita.
3. **Evidencia Obrigatoria:** toda alteracao de codigo ou teste so e dada como concluida apos `py_compile` e execucao da suite de testes sem falhas.
