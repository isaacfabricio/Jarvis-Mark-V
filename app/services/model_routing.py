from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class TaskProfile:
    mode: str
    temperature: float
    top_p: float
    max_tokens: int


TASK_PROFILES: dict[str, TaskProfile] = {
    "auditoria": TaskProfile(mode="auditoria", temperature=0.1, top_p=0.85, max_tokens=2048),
    "codigo": TaskProfile(mode="codigo", temperature=0.15, top_p=0.9, max_tokens=4096),
    "pesquisa": TaskProfile(mode="pesquisa", temperature=0.3, top_p=0.92, max_tokens=3072),
    "chat": TaskProfile(mode="chat", temperature=0.6, top_p=0.95, max_tokens=2048),
}


def get_task_profile(mode: str) -> TaskProfile:
    key = (mode or "chat").strip().lower()
    return TASK_PROFILES.get(key, TASK_PROFILES["chat"])


def _is_retriable_error(exc: Exception) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(token in text for token in ("429", "quota", "rate", "timeout", "timed out", "temporarily"))


def execute_with_fallback(
    candidates: list[str],
    runner: Callable[[str, TaskProfile], T],
    mode: str = "codigo",
) -> tuple[str, T]:
    if not candidates:
        raise ValueError("Lista de modelos/endpoints de fallback vazia.")
    profile = get_task_profile(mode)
    last_exc: Exception | None = None

    for idx, model_id in enumerate(candidates):
        try:
            result = runner(model_id, profile)
            return model_id, result
        except Exception as exc:
            last_exc = exc
            is_last = idx == len(candidates) - 1
            if is_last or not _is_retriable_error(exc):
                raise
    assert last_exc is not None
    raise last_exc
