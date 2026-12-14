from __future__ import annotations

import re

_DANGEROUS_PATTERNS = [
    re.compile(r"\.\.[/\\]"),
    re.compile(r"(?i)<\s*script\b"),
    re.compile(r"(?i)\b(drop\s+table|union\s+select|xp_cmdshell)\b"),
]


def inspect_request_target(path: str, max_length: int = 2048) -> tuple[bool, str]:
    if not path or len(path) > max_length:
        return False, "Caminho vazio ou excede o limite de tamanho."
    for pat in _DANGEROUS_PATTERNS:
        if pat.search(path):
            return False, f"Padrao suspeito detectado no caminho: {pat.pattern}"
    return True, "ok"


def sanitize_text(value: str, max_chars: int = 4000) -> str:
    cleaned = (value or "").replace("\x00", "").strip()
    return cleaned[:max_chars]
