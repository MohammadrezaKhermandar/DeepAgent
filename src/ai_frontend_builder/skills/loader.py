"""Discoverable skill loader."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


@dataclass(frozen=True)
class SkillMetadata:
    name: str
    description: str
    version: str
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Skill:
    metadata: SkillMetadata
    body: str
    path: Path


class SkillLoader:
    """Discover and load skills from ``skills/<name>/SKILL.md``."""

    REQUIRED_FIELDS = ("name", "description", "version", "tags")

    def __init__(self, skills_dir: Path | str) -> None:
        self.skills_dir = Path(skills_dir)

    def discover(self) -> list[Skill]:
        if not self.skills_dir.is_dir():
            logger.warning("Skills directory not found: %s", self.skills_dir)
            return []

        skills: list[Skill] = []
        for child in sorted(self.skills_dir.iterdir()):
            if not child.is_dir():
                continue
            skill_path = child / "SKILL.md"
            if not skill_path.is_file():
                logger.warning("Skipping skill dir without SKILL.md: %s", child.name)
                continue
            skill = self._load_file(skill_path)
            if skill is not None:
                skills.append(skill)
        return skills

    def list_skills(self) -> list[SkillMetadata]:
        return [skill.metadata for skill in self.discover()]

    def load_skill(self, name: str) -> Skill:
        for skill in self.discover():
            if skill.metadata.name == name:
                return skill
        raise KeyError(f"Skill not found: {name}")

    def names(self) -> list[str]:
        return [meta.name for meta in self.list_skills()]

    def _load_file(self, path: Path) -> Skill | None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("Failed to read skill %s: %s", path, exc)
            return None

        match = FRONTMATTER_RE.match(text)
        if not match:
            logger.warning("Invalid skill (missing YAML frontmatter): %s", path)
            return None

        try:
            meta_raw = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError as exc:
            logger.warning("Invalid skill YAML in %s: %s", path, exc)
            return None

        if not isinstance(meta_raw, dict):
            logger.warning("Invalid skill frontmatter (expected mapping): %s", path)
            return None

        missing = [key for key in self.REQUIRED_FIELDS if key not in meta_raw]
        if missing:
            logger.warning("Invalid skill %s — missing fields: %s", path, ", ".join(missing))
            return None

        tags = meta_raw.get("tags") or []
        if not isinstance(tags, list):
            logger.warning("Invalid skill %s — tags must be a list", path)
            return None

        try:
            metadata = SkillMetadata(
                name=str(meta_raw["name"]),
                description=str(meta_raw["description"]),
                version=str(meta_raw["version"]),
                tags=[str(tag) for tag in tags],
            )
        except (TypeError, ValueError) as exc:
            logger.warning("Invalid skill metadata in %s: %s", path, exc)
            return None

        return Skill(metadata=metadata, body=match.group(2).strip(), path=path)
