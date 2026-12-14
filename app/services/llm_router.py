from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Literal

import requests
from google import genai
from google.genai import types

logger = logging.getLogger("JARVIS-Router")

RouteStrategy = Literal["auto", "local_first", "cloud_first"]


@dataclass
class RouterResult:
    provider: Literal["gemini", "ollama"]
    model: str
    text: str
    fallback_used: bool
    reason: str = ""


class LLMRouter:
    """Roteia prompts entre Gemini e Ollama local com fallback automático."""

    def __init__(
        self,
        gemini_client: genai.Client,
        gemini_model: str | None = None,
        ollama_url: str | None = None,
        ollama_model: str | None = None,
        strategy: RouteStrategy = "auto",
    ) -> None:
        self.gemini_client = gemini_client
        self.gemini_model = gemini_model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.ollama_url = (ollama_url or os.getenv("OLLAMA_URL", "http://localhost:11434")).rstrip("/")
        self.ollama_model = ollama_model or os.getenv("OLLAMA_MODEL", "llama3")
        self.strategy: RouteStrategy = strategy

    def _call_gemini(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.6,
        tools: list[Any] | None = None,
    ) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            temperature=temperature,
            tools=tools or None,
        )
        response = self.gemini_client.models.generate_content(
            model=self.gemini_model,
            contents=prompt,
            config=config,
        )
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise RuntimeError("Resposta vazia retornada pelo Gemini.")
        return text

    def _call_ollama(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.6,
        timeout: int = 35,
    ) -> str:
        full_prompt = f"{system_instruction}\n\n{prompt}".strip() if system_instruction else prompt
        resp = requests.post(
            f"{self.ollama_url}/api/generate",
            json={
                "model": self.ollama_model,
                "prompt": full_prompt,
                "stream": False,
                "options": {"temperature": temperature},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        text = (data.get("response") or "").strip()
        if not text:
            raise RuntimeError("Resposta vazia retornada pelo Ollama.")
        return text

    def _is_simple_task(self, prompt: str) -> bool:
        clean = prompt.strip()
        return len(clean) < 180 and "\n" not in clean

    def generate(
        self,
        prompt: str,
        *,
        system_instruction: str = "",
        temperature: float = 0.6,
        tools: list[Any] | None = None,
        strategy: RouteStrategy | None = None,
    ) -> RouterResult:
        mode = strategy or self.strategy
        prefer_local = (mode == "local_first") or (mode == "auto" and self._is_simple_task(prompt) and not tools)

        order: list[Literal["ollama", "gemini"]] = (
            ["ollama", "gemini"] if prefer_local else ["gemini", "ollama"]
        )

        errors: list[str] = []
        for idx, provider in enumerate(order):
            fallback_used = idx > 0
            try:
                if provider == "ollama":
                    text = self._call_ollama(prompt, system_instruction=system_instruction, temperature=temperature)
                    return RouterResult(
                        provider="ollama",
                        model=self.ollama_model,
                        text=text,
                        fallback_used=fallback_used,
                        reason="; ".join(errors) if fallback_used else "Rota local Ollama",
                    )

                text = self._call_gemini(
                    prompt,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    tools=tools,
                )
                return RouterResult(
                    provider="gemini",
                    model=self.gemini_model,
                    text=text,
                    fallback_used=fallback_used,
                    reason="; ".join(errors) if fallback_used else "Rota nuvem Gemini",
                )
            except Exception as exc:
                msg = f"{provider}: {type(exc).__name__}: {exc}"
                logger.warning("[LLMRouter] Falha em %s", msg)
                errors.append(msg)

        raise RuntimeError(f"Todos os provedores falharam -> {' | '.join(errors)}")
