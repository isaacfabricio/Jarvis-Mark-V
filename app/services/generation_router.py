from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Callable

from app.services.model_routing import TaskProfile, execute_with_fallback, get_task_profile


@dataclass
class GenerationResult:
    model_used: str
    mode: str
    temperature: float
    top_p: float
    max_tokens: int
    content: str


def default_model_candidates() -> list[str]:
    raw = os.getenv("JARVIS_MODEL_CANDIDATES", "")
    if raw.strip():
        return [item.strip() for item in raw.split(",") if item.strip()]
    return [
        os.getenv("JARVIS_PRIMARY_MODEL", "gemini-2.5-flash"),
        os.getenv("JARVIS_SECONDARY_MODEL", "gemini-2.5-pro"),
        os.getenv("JARVIS_LOCAL_MODEL", "ollama:llama3.2"),
    ]


def generate_response_with_routing(
    prompt: str,
    mode: str = "chat",
    candidates: list[str] | None = None,
    provider_call: Callable[[str, str, TaskProfile], str] | None = None,
) -> GenerationResult:
    profile = get_task_profile(mode)
    model_list = candidates or default_model_candidates()

    def _runner(model_id: str, active_profile: TaskProfile) -> str:
        if provider_call is not None:
            return provider_call(model_id, prompt, active_profile)
        raise RuntimeError(
            f"Nenhum provider_call configurado para executar o modelo '{model_id}'."
        )

    chosen_model, text = execute_with_fallback(
        candidates=model_list,
        runner=_runner,
        mode=profile.mode,
    )
    return GenerationResult(
        model_used=chosen_model,
        mode=profile.mode,
        temperature=profile.temperature,
        top_p=profile.top_p,
        max_tokens=profile.max_tokens,
        content=text,
    )
