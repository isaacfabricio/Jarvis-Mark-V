from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Any


@dataclass
class JarvisSkill:
    """Representa uma habilidade modular e plugável do J.A.R.V.I.S."""

    name: str
    description: str
    category: str
    handler: Callable[..., Any]
    enabled: bool = True
    requires_approval: bool = False
    tags: list[str] = field(default_factory=list)

    def to_metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "enabled": self.enabled,
            "requires_approval": self.requires_approval,
            "tags": self.tags,
        }
