"""SkillExecutionService — discover and record Phase 5 skill usage."""

from __future__ import annotations

from pathlib import Path

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.models import SkillExecutionRecord
from ai_frontend_builder.skills.loader import Skill, SkillLoader
from ai_frontend_builder.tools.event_logger import EventLogger


class SkillExecutionService:
    """Load discoverable skills and emit structured execution events."""

    def __init__(self, *, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.skills_dir = self.settings.resolve_skills_dir()
        self.loader = SkillLoader(self.skills_dir)

    def discover_and_log(self, logger: EventLogger) -> list[Skill]:
        skills = self.loader.discover()
        for skill in skills:
            logger.append(
                "skill_discovered",
                metadata={
                    "skill_name": skill.metadata.name,
                    "skill_version": skill.metadata.version,
                    "skill_path": self._relative_skill_path(skill.path),
                },
            )
        return skills

    def load_skill(self, name: str, logger: EventLogger) -> Skill | None:
        logger.append(
            "skill_execution_started",
            metadata={"skill_name": name},
        )
        try:
            skill = self.loader.load_skill(name)
        except KeyError as exc:
            logger.append(
                "skill_execution_failed",
                metadata={"skill_name": name, "error": str(exc)},
            )
            return None

        logger.append(
            "skill_loaded",
            metadata={
                "skill_name": skill.metadata.name,
                "skill_version": skill.metadata.version,
                "skill_path": self._relative_skill_path(skill.path),
            },
        )
        logger.append(
            "skill_execution_completed",
            metadata={"skill_name": skill.metadata.name, "result": "loaded"},
        )
        return skill

    def build_record(
        self,
        skill: Skill,
        report_path: str,
        applied_checks: list[str],
        result: str,
    ) -> SkillExecutionRecord:
        return SkillExecutionRecord(
            skill_name=skill.metadata.name,
            skill_version=skill.metadata.version,
            skill_path=self._relative_skill_path(skill.path),
            applied_checks=list(applied_checks),
            execution_result=result,
            report_path=report_path,
        )

    def _relative_skill_path(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.skills_dir.resolve()))
        except ValueError:
            return str(path)
