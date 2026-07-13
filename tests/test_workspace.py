"""WorkspaceManager security and path tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager


def test_create_project_and_write_read(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="demo-fa")
    assert pid == "demo-fa"
    wm.write_text(pid, "input/brief.md", "سلام\n")
    assert wm.read_text(pid, "input/brief.md") == "سلام\n"
    wm.write_json(pid, "plan/plan.json", {"ok": True, "name": "نوآ"})
    data = wm.read_json(pid, "plan/plan.json")
    assert data["name"] == "نوآ"


def test_rejects_invalid_project_id() -> None:
    with pytest.raises(WorkspaceError):
        WorkspaceManager.normalize_project_id("../etc")


def test_rejects_path_traversal(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="safe-proj")
    with pytest.raises(WorkspaceError):
        wm.resolve_path(pid, "../other/secret.txt")
    with pytest.raises(WorkspaceError):
        wm.write_text(pid, "../../outside.txt", "nope")


def test_rejects_absolute_path(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="abs-proj")
    absolute = str(tmp_path / "escape.txt")
    with pytest.raises(WorkspaceError):
        wm.resolve_path(pid, absolute)
