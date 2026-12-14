from __future__ import annotations

import logging
from typing import Callable, Any

from app.skills.base import JarvisSkill

logger = logging.getLogger("JARVIS-SkillRegistry")


class SkillRegistry:
    """Registro central de skills modulares do J.A.R.V.I.S."""

    def __init__(self) -> None:
        self._skills: dict[str, JarvisSkill] = {}

    def register(self, skill: JarvisSkill) -> None:
        self._skills[skill.name] = skill
        logger.info("[SkillRegistry] Skill registrada: %s (enabled=%s)", skill.name, skill.enabled)

    def set_enabled(self, name: str, enabled: bool) -> dict[str, Any]:
        if name not in self._skills:
            raise KeyError(f"Skill '{name}' não encontrada.")
        self._skills[name].enabled = enabled
        return self._skills[name].to_metadata()

    def get_active_tools(self) -> list[Callable[..., Any]]:
        """Retorna as funções Python das skills habilitadas para injeção no Gemini."""
        return [skill.handler for skill in self._skills.values() if skill.enabled]

    def list_skills(self) -> list[dict[str, Any]]:
        return [skill.to_metadata() for skill in self._skills.values()]

    def execute(self, name: str, **kwargs: Any) -> Any:
        if name not in self._skills:
            raise KeyError(f"Skill '{name}' não encontrada.")
        skill = self._skills[name]
        if not skill.enabled:
            raise PermissionError(f"Skill '{name}' está desativada.")
        return skill.handler(**kwargs)
