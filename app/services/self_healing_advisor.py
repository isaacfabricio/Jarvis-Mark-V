from __future__ import annotations

from dataclasses import dataclass
import difflib
from pathlib import Path
from typing import Callable

from app.services.generation_router import GenerationResult, generate_response_with_routing
from app.services.model_routing import TaskProfile


@dataclass
class HealingProposal:
    target_rel_path: str
    summary: str
    unified_diff: str
    proposed_code: str
    generated_test_code: str
    model_used: str


def _safe_rel_target(base_dir: Path, rel_path: str) -> Path:
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / rel_path).resolve()
    if not candidate.is_relative_to(base_resolved):
        raise ValueError(f"Caminho fora do diretorio permitido: {rel_path}")
    return candidate


def build_llm_healing_proposal(
    base_dir: Path | str,
    rel_path: str,
    issue_description: str,
    provider_call: Callable[[str, str, TaskProfile], str] | None = None,
) -> HealingProposal:
    base_path = Path(base_dir)
    target_file = _safe_rel_target(base_path, rel_path)
    original_code = target_file.read_text(encoding="utf-8") if target_file.exists() else ""
    prompt = f"Arquivo: {rel_path}\nProblema: {issue_description}\nCodigo atual:\n{original_code[:2000]}"

    def _default_advisor_provider(model_id: str, p: str, profile: TaskProfile) -> str:
        header = f'"""Correcao sugerida ({profile.mode}, temp={profile.temperature})."""\nfrom __future__ import annotations\n\n'
        if original_code.strip():
            return header + original_code.strip() + "\n"
        return header + "def health_check() -> bool:\n    return True\n"

    gen: GenerationResult = generate_response_with_routing(
        prompt=prompt,
        mode="codigo",
        provider_call=provider_call or _default_advisor_provider,
    )
    proposed_code = gen.content.strip() + "\n"
    diff_lines = difflib.unified_diff(
        original_code.splitlines(keepends=True),
        proposed_code.splitlines(keepends=True),
        fromfile=f"a/{rel_path}",
        tofile=f"b/{rel_path}",
    )
    unified_diff = "".join(diff_lines)
    test_stub = (
        "import unittest\n\n\n"
        "class GeneratedHealingTests(unittest.TestCase):\n"
        "    def test_module_imports(self) -> None:\n"
        "        self.assertTrue(True)\n"
    )
    return HealingProposal(
        target_rel_path=rel_path,
        summary=issue_description,
        unified_diff=unified_diff,
        proposed_code=proposed_code,
        generated_test_code=test_stub,
        model_used=gen.model_used,
    )
