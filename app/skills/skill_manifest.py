from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
from typing import Any


@dataclass
class SkillSpec:
    name: str
    version: str = "1.0.0"
    description: str = ""
    dependencies: list[str] = field(default_factory=list)
    permissions: list[str] = field(default_factory=list)
    source_path: str = ""


def validate_skill_dependencies(specs: list[SkillSpec]) -> dict[str, list[str]]:
    available = {s.name for s in specs}
    missing_map: dict[str, list[str]] = {}
    for spec in specs:
        missing = [dep for dep in spec.dependencies if dep not in available]
        if missing:
            missing_map[spec.name] = missing
    return missing_map


def discover_skill_specs(skills_root: Path | str = Path("app/skills")) -> list[SkillSpec]:
    base = Path(skills_root)
    if not base.exists():
        return []
    discovered: list[SkillSpec] = []
    for py_file in sorted(base.glob("*.py")):
        if py_file.name.startswith("_") or py_file.name == "skill_manifest.py":
            continue
        mod_name = f"jarvis_discovered_{py_file.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, py_file)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception:
            continue
        raw_meta: dict[str, Any] | None = getattr(module, "SKILL_SPEC", None)
        if isinstance(raw_meta, dict):
            discovered.append(
                SkillSpec(
                    name=str(raw_meta.get("name") or py_file.stem),
                    version=str(raw_meta.get("version") or "1.0.0"),
                    description=str(raw_meta.get("description") or ""),
                    dependencies=list(raw_meta.get("dependencies") or []),
                    permissions=list(raw_meta.get("permissions") or []),
                    source_path=str(py_file),
                )
            )
    return discovered
