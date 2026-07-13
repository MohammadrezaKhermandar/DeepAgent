"""Skill discovery tests."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from ai_frontend_builder.config.settings import repo_root
from ai_frontend_builder.skills.loader import SkillLoader


def test_lists_accessibility_and_seo() -> None:
    loader = SkillLoader(repo_root() / "skills")
    names = set(loader.names())
    assert "accessibility" in names
    assert "seo" in names


def test_load_skill_by_name() -> None:
    loader = SkillLoader(repo_root() / "skills")
    skill = loader.load_skill("accessibility")
    assert skill.metadata.version == "1.0.0"
    assert "focus" in skill.body.lower() or "Focus" in skill.body


def test_invalid_skill_is_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    bad = tmp_path / "broken"
    bad.mkdir()
    (bad / "SKILL.md").write_text("# no frontmatter\n", encoding="utf-8")
    good = tmp_path / "ok"
    good.mkdir()
    (good / "SKILL.md").write_text(
        "---\nname: ok\ndescription: fine\nversion: '1.0.0'\ntags:\n  - t\n---\n\nBody\n",
        encoding="utf-8",
    )
    loader = SkillLoader(tmp_path)
    with caplog.at_level(logging.WARNING):
        skills = loader.discover()
    assert [s.metadata.name for s in skills] == ["ok"]
    assert any("Invalid skill" in record.message for record in caplog.records)
