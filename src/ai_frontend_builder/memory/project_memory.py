"""Project memory persistence helpers."""

from __future__ import annotations

from ai_frontend_builder.contracts.models import ProjectMemory, to_json_dict, utc_now
from ai_frontend_builder.filesystem.workspace import WorkspaceManager


class ProjectMemoryStore:
    """Read/write stable project memory (not full conversation transcripts)."""

    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace

    def initialize(self, project_id: str) -> ProjectMemory:
        memory = ProjectMemory(project_id=project_id)
        self.save(memory)
        return memory

    def save(self, memory: ProjectMemory) -> None:
        memory.updated_at = utc_now()
        self.workspace.write_json(
            memory.project_id,
            "memory/project-memory.json",
            to_json_dict(memory),
        )

    def load(self, project_id: str) -> ProjectMemory:
        data = self.workspace.read_json(project_id, "memory/project-memory.json")
        return ProjectMemory.model_validate(data)

    def update_from_requirements(
        self,
        memory: ProjectMemory,
        *,
        product_name: str,
        pages: list[str],
        unresolved_questions: list[str],
        decisions: list[str] | None = None,
    ) -> ProjectMemory:
        memory.page_list = pages
        memory.unresolved_questions = unresolved_questions
        if decisions:
            memory.stable_decisions.extend(decisions)
        memory.stable_decisions.append(f"product_name={product_name}")
        memory.artifact_refs["requirements"] = "specs/requirements.json"
        memory.artifact_refs["pages"] = "specs/pages.json"
        self.save(memory)
        return memory
