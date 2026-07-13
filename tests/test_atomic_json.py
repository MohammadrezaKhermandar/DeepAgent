"""Atomic JSON persistence tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from ai_frontend_builder.filesystem.atomic import read_json, write_json_atomic


def test_write_json_atomic_utf8(tmp_path: Path) -> None:
    path = tmp_path / "data.json"
    write_json_atomic(path, {"title": "خانه", "ok": True})
    data = read_json(path)
    assert data["title"] == "خانه"
    raw = path.read_text(encoding="utf-8")
    assert "خانه" in raw
    assert "\\u" not in raw


def test_failed_replace_does_not_corrupt_existing(tmp_path: Path) -> None:
    path = tmp_path / "plan.json"
    write_json_atomic(path, {"version": 1})

    def boom(*_args: object, **_kwargs: object) -> None:
        raise OSError("simulated replace failure")

    with (
        mock.patch("ai_frontend_builder.filesystem.atomic.os.replace", side_effect=boom),
        pytest.raises(OSError),
    ):
        write_json_atomic(path, {"version": 2, "corrupt": True})

    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1}
    leftovers = list(tmp_path.glob(".plan.json.*.tmp"))
    assert leftovers == []
