from __future__ import annotations
from typing import Literal




import ast

import hashlib

import json

import py_compile

import shutil

import subprocess

import sys

from dataclasses import asdict, dataclass

from datetime import datetime, timezone

from pathlib import Path

from typing import Any, Literal



try:

    from app.services.task_board_service import task_board

except ImportError:

    task_board = None  # type: ignore[assignment]



AutonomyMode = Literal["ask", "edits", "autonomous"]



BASE_DIR = Path(__file__).resolve().parents[2]

CHECKPOINT_DIR = BASE_DIR / ".jarvis_checkpoints"

AUDIT_LOG_PATH = BASE_DIR / "audit_self_healing.jsonl"

RECURRING_FAILURES_PATH = BASE_DIR / "recurring_failures.json"



PROTECTED_PREFIXES = (

    ".env",

    ".git",

    "vault_jarvis",

    "app/services/self_healing_service.py",

)



ALLOWED_ROOTS = (

    "app/",

    "frontend/",

    "wiki/",

)





@dataclass

class HealingCycleResult:

    run_id: str

    timestamp: str

    target_file: str

    status: Literal["applied", "rolled_back", "blocked", "pending_approval"]

    reason: str

    checkpoint_path: str | None

    checks: dict[str, Any]

    diff_preview: dict[str, Any]



    def to_dict(self) -> dict[str, Any]:

        return asdict(self)





def _utc_now() -> str:

    return datetime.now(timezone.utc).isoformat()





def _sha256_text(content: str) -> str:

    return hashlib.sha256(content.encode("utf-8")).hexdigest()





def _normalize_rel_path(file_path: str) -> tuple[Path, str]:
    cleaned = (file_path or "").strip().replace("\\", "/")
    if not cleaned or "\x00" in cleaned:
        raise ValueError("Caminho de arquivo invalido ou vazio.")
    raw_path = Path(cleaned)
    if raw_path.is_absolute():
        raise ValueError("Caminhos absolutos nao sao permitidos.")
    base_resolved = BASE_DIR.resolve()
    resolved = (base_resolved / raw_path).resolve()
    if not resolved.is_relative_to(base_resolved) or resolved == base_resolved:
        raise ValueError(f"Caminho fora do diretorio permitido: {file_path}")
    rel_str = resolved.relative_to(base_resolved).as_posix()
    return resolved, rel_str

def _is_protected(rel_posix: str) -> tuple[bool, str]:

    if rel_posix.startswith(PROTECTED_PREFIXES) or f"/{PROTECTED_PREFIXES[3]}" in f"/{rel_posix}":

        return True, f"Caminho protegido por política de segurança: {rel_posix}"

    if not rel_posix.startswith(ALLOWED_ROOTS):

        return True, f"Caminho fora dos diretórios habilitados para auto-melhoria: {rel_posix}"

    return False, ""





def _record_audit(record: dict[str, Any]) -> None:

    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    with AUDIT_LOG_PATH.open("a", encoding="utf-8") as fh:

        fh.write(json.dumps(record, ensure_ascii=False) + "\n")





def _sync_task_board_init(run_id: str, alvo: str, autonomia: AutonomyMode) -> None:

    if task_board is None:

        return

    try:

        task_board.criar_tarefa(

            task_id=run_id,

            titulo=f"Auto-melhoria em {alvo}",

            responsavel="Self-Healing Engine",

            departamento="engenharia",

            entrega=alvo,

            proximo_passo="Validar permissões, gerar proposta e executar checagens.",

            requer_aprovacao=autonomia in ("ask", "edits"),

            status_inicial="em_execucao",

        )

    except Exception:

        pass





def _sync_task_board_end(run_id: str, res: HealingCycleResult) -> None:

    if task_board is None:

        return

    try:

        if res.status == "pending_approval":

            task_board.registrar_evento(

                run_id,

                tipo="checkpoint",

                ator="Self-Healing Engine",

                resumo=res.reason,

                novo_status="aguardando_aprovacao",

                proximo_passo="Aprovar ou rejeitar alteração via /api/self-healing.",

                detalhes=res.diff_preview,

            )

        elif res.status == "applied":

            task_board.registrar_evento(

                run_id,

                tipo="conclusao",

                ator="Self-Healing Engine",

                resumo=res.reason,

                novo_status="concluida",

                entrega=f"{res.target_file} (checkpoint: {res.checkpoint_path})",

                proximo_passo="Concluído.",

                detalhes=res.checks,

            )

        else:

            task_board.registrar_evento(

                run_id,

                tipo="falha",

                ator="Self-Healing Engine",

                resumo=res.reason,

                novo_status="falha",

                proximo_passo="Revisar diagnóstico ou rejeição.",

                detalhes=res.checks,

            )

    except Exception:

        pass





def registrar_falha_recorrente(origem: str, mensagem_erro: str) -> dict[str, Any]:

    assinatura = hashlib.sha256(f"{origem}:{mensagem_erro.strip()}".encode("utf-8")).hexdigest()[:12]

    dados: dict[str, Any] = {"updated_at": _utc_now(), "ocorrencias": {}}

    if RECURRING_FAILURES_PATH.exists():

        try:

            dados = json.loads(RECURRING_FAILURES_PATH.read_text(encoding="utf-8"))

        except Exception:

            dados = {"updated_at": _utc_now(), "ocorrencias": {}}



    ocorrencias = dados.setdefault("ocorrencias", {})

    item = ocorrencias.get(

        assinatura,

        {

            "assinatura": assinatura,

            "origem": origem,

            "mensagem": mensagem_erro.strip()[:300],

            "contagem": 0,

            "primeira_vez": _utc_now(),

        },

    )

    item["contagem"] = int(item.get("contagem", 0)) + 1

    item["ultima_vez"] = _utc_now()

    ocorrencias[assinatura] = item

    dados["updated_at"] = _utc_now()



    RECURRING_FAILURES_PATH.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")

    return item





def listar_falhas_recorrentes(top_n: int = 10) -> list[dict[str, Any]]:

    if not RECURRING_FAILURES_PATH.exists():

        return []

    try:

        dados = json.loads(RECURRING_FAILURES_PATH.read_text(encoding="utf-8"))

        itens = list(dados.get("ocorrencias", {}).values())

        itens.sort(key=lambda x: x.get("contagem", 0), reverse=True)

        return itens[:top_n]

    except Exception:

        return []





def _has_pytest_targets() -> bool:

    tests_dir = BASE_DIR / "tests"

    if tests_dir.exists() and any(tests_dir.rglob("test_*.py")):

        return True

    return any(BASE_DIR.glob("test_*.py"))





def _run_pytest_check() -> dict[str, Any]:

    if not _has_pytest_targets():

        return {"check": "pytest", "ok": True, "skipped": True, "reason": "Nenhum arquivo test_*.py encontrado."}



    try:

        proc = subprocess.run(

            [sys.executable, "-m", "pytest", "-q", "--maxfail=3"],

            cwd=str(BASE_DIR),

            capture_output=True,

            text=True,

            timeout=60,

        )

        ok = proc.returncode == 0

        output_tail = (proc.stdout or proc.stderr or "").strip().splitlines()[-6:]

        return {

            "check": "pytest",

            "ok": ok,

            "skipped": False,

            "returncode": proc.returncode,

            "summary": " | ".join(output_tail),

        }

    except FileNotFoundError:

        return {"check": "pytest", "ok": True, "skipped": True, "reason": "pytest não instalado no ambiente."}

    except Exception as exc:

        return {"check": "pytest", "ok": False, "skipped": False, "error": str(exc)}





def _propose_improvement(rel_posix: str, original_content: str, hint: str = "") -> tuple[str, list[str]]:

    actions: list[str] = []

    updated = original_content



    if rel_posix.endswith(".py"):

        stripped = updated.lstrip()

        if not stripped.startswith(('"""', "'''")):

            header = f'"""Módulo {rel_posix} — revisado pelo ciclo de auto-melhoria J.A.R.V.I.S."""\n\n'

            updated = header + updated

            actions.append("Adicionada docstring padrão de rastreabilidade no topo do módulo.")



        if "from __future__ import annotations" not in updated and "import " in updated:

            lines = updated.splitlines()

            insert_idx = 0

            if lines and lines[0].startswith('"""'):

                for idx in range(1, len(lines)):

                    if lines[idx].endswith('"""'):

                        insert_idx = idx + 1

                        break

            lines.insert(insert_idx, "from __future__ import annotations")

            updated = "\n".join(lines) + "\n"

            actions.append("Incluído 'from __future__ import annotations' para tipagem segura.")



    if not updated.endswith("\n"):

        updated = updated + "\n"

        actions.append("Padronizada quebra de linha final (EOF).")



    if hint.strip():

        actions.append(f"Contexto de diagnóstico considerado: {hint.strip()[:160]}")



    if not actions:

        actions.append("Nenhuma alteração necessária; código já em conformidade.")



    return updated, actions





def _validate_candidate(candidate_path: Path, rel_posix: str) -> dict[str, Any]:

    checks: dict[str, Any] = {"passed": True, "details": []}



    if rel_posix.endswith(".py"):

        source = candidate_path.read_text(encoding="utf-8")

        try:

            tree = ast.parse(source, filename=rel_posix)

            checks["details"].append({"check": "ast_parse", "ok": True, "nodes": len(list(ast.walk(tree)))})

        except SyntaxError as exc:

            checks["passed"] = False

            checks["details"].append({"check": "ast_parse", "ok": False, "error": str(exc)})

            return checks



        try:

            py_compile.compile(str(candidate_path), doraise=True)

            checks["details"].append({"check": "py_compile", "ok": True})

        except py_compile.PyCompileError as exc:

            checks["passed"] = False

            checks["details"].append({"check": "py_compile", "ok": False, "error": str(exc)})

            return checks



    elif rel_posix.endswith(".json"):

        try:

            json.loads(candidate_path.read_text(encoding="utf-8"))

            checks["details"].append({"check": "json_parse", "ok": True})

        except json.JSONDecodeError as exc:

            checks["passed"] = False

            checks["details"].append({"check": "json_parse", "ok": False, "error": str(exc)})

            return checks



    pytest_result = _run_pytest_check()

    checks["details"].append(pytest_result)

    if not pytest_result.get("ok", False):

        checks["passed"] = False



    return checks





def executar_ciclo_auto_melhoria(

    arquivo: str,

    *,

    autonomia: AutonomyMode = "edits",

    aprovado: bool = False,

    observacao: str = "",

    conteudo_proposto: str | None = None,

) -> dict[str, Any]:

    run_id = f"heal-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{_sha256_text(arquivo + _utc_now())[:6]}"

    ts = _utc_now()

    _sync_task_board_init(run_id, arquivo, autonomia)



    try:

        target_path, rel_posix = _normalize_rel_path(arquivo)

    except ValueError as exc:

        res = HealingCycleResult(

            run_id=run_id,

            timestamp=ts,

            target_file=arquivo,

            status="blocked",

            reason=str(exc),

            checkpoint_path=None,

            checks={"passed": False, "details": []},

            diff_preview={"changed": False},

        )

        _record_audit(res.to_dict())

        _sync_task_board_end(run_id, res)

        return res.to_dict()



    blocked, block_reason = _is_protected(rel_posix)

    if blocked:

        res = HealingCycleResult(

            run_id=run_id,

            timestamp=ts,

            target_file=rel_posix,

            status="blocked",

            reason=block_reason,

            checkpoint_path=None,

            checks={"passed": False, "details": []},

            diff_preview={"changed": False},

        )

        _record_audit(res.to_dict())

        _sync_task_board_end(run_id, res)

        return res.to_dict()



    if not target_path.exists() or not target_path.is_file():

        res = HealingCycleResult(

            run_id=run_id,

            timestamp=ts,

            target_file=rel_posix,

            status="blocked",

            reason="Arquivo alvo não encontrado.",

            checkpoint_path=None,

            checks={"passed": False, "details": []},

            diff_preview={"changed": False},

        )

        _record_audit(res.to_dict())

        _sync_task_board_end(run_id, res)

        return res.to_dict()



    original_content = target_path.read_text(encoding="utf-8")

    original_hash = _sha256_text(original_content)



    if conteudo_proposto is not None:

        proposed_content = conteudo_proposto

        actions = ["Conteúdo proposto fornecido explicitamente para validação."]

    else:

        proposed_content, actions = _propose_improvement(rel_posix, original_content, hint=observacao)



    proposed_hash = _sha256_text(proposed_content)

    diff_meta = {

        "changed": original_hash != proposed_hash,

        "sha256_before": original_hash[:12],

        "sha256_after": proposed_hash[:12],

        "lines_before": len(original_content.splitlines()),

        "lines_after": len(proposed_content.splitlines()),

        "actions": actions,

    }



    if autonomia in ("ask", "edits") and not aprovado:

        res = HealingCycleResult(

            run_id=run_id,

            timestamp=ts,

            target_file=rel_posix,

            status="pending_approval",

            reason=f"Aprovação requerida no modo de autonomia '{autonomia}'.",

            checkpoint_path=None,

            checks={"passed": None, "details": []},

            diff_preview=diff_meta,

        )

        _record_audit(res.to_dict())

        _sync_task_board_end(run_id, res)

        return res.to_dict()



    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

    checkpoint_file = CHECKPOINT_DIR / f"{run_id}_{target_path.name}.bak"

    shutil.copy2(target_path, checkpoint_file)



    try:

        target_path.write_text(proposed_content, encoding="utf-8")

        checks = _validate_candidate(target_path, rel_posix)



        if not checks["passed"]:

            shutil.copy2(checkpoint_file, target_path)

            registrar_falha_recorrente(rel_posix, "Validação falhou após aplicação (AST/compile/pytest).")

            res = HealingCycleResult(

                run_id=run_id,

                timestamp=ts,

                target_file=rel_posix,

                status="rolled_back",

                reason="Validação falhou após aplicação; arquivo restaurado do checkpoint.",

                checkpoint_path=checkpoint_file.as_posix(),

                checks=checks,

                diff_preview=diff_meta,

            )

            _record_audit(res.to_dict())

            _sync_task_board_end(run_id, res)

            return res.to_dict()



        res = HealingCycleResult(

            run_id=run_id,

            timestamp=ts,

            target_file=rel_posix,

            status="applied",

            reason="Melhoria aplicada e validada com sucesso.",

            checkpoint_path=checkpoint_file.as_posix(),

            checks=checks,

            diff_preview=diff_meta,

        )

        _record_audit(res.to_dict())

        _sync_task_board_end(run_id, res)

        return res.to_dict()



    except Exception as exc:

        if checkpoint_file.exists():

            shutil.copy2(checkpoint_file, target_path)

        registrar_falha_recorrente(rel_posix, str(exc))

        res = HealingCycleResult(

            run_id=run_id,

            timestamp=ts,

            target_file=rel_posix,

            status="rolled_back",

            reason=f"Exceção durante execução; rollback automático concluído: {exc}",

            checkpoint_path=checkpoint_file.as_posix(),

            checks={"passed": False, "details": [{"check": "runtime", "ok": False, "error": str(exc)}]},

            diff_preview=diff_meta,

        )

        _record_audit(res.to_dict())

        _sync_task_board_end(run_id, res)

        return res.to_dict()





AutonomyMode = Literal["ask", "edits", "autonomous"]

_VALID_MODES: set[str] = {"ask", "edits", "autonomous"}





def diagnosticar_e_corrigir_codigo(

    arquivo: str,

    *,

    autonomia: AutonomyMode = "edits",

    aprovado: bool = False,

    observacao: str = "",

    conteudo_proposto: str | None = None,

) -> dict[str, Any]:

    caminho = (arquivo or "").strip()

    if not caminho:

        return {"ok": False, "error": "Caminho de arquivo vazio ou invalido."}



    if autonomia not in _VALID_MODES:

        return {"ok": False, "error": f"Modo de autonomia invalido: {autonomia}"}



    return executar_ciclo_auto_melhoria(

        caminho,

        autonomia=autonomia,

        aprovado=aprovado,

        observacao=observacao,

        conteudo_proposto=conteudo_proposto,

    )

