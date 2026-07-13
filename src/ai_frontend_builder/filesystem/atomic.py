"""Atomic UTF-8 file writers."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def write_text_atomic(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write text atomically using a temp file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def write_json_atomic(
    path: Path,
    data: Any,
    *,
    encoding: str = "utf-8",
    indent: int = 2,
) -> None:
    """Serialize ``data`` to UTF-8 JSON with ``ensure_ascii=False`` and atomic replace."""
    payload = json.dumps(data, ensure_ascii=False, indent=indent) + "\n"
    write_text_atomic(path, payload, encoding=encoding)


def read_json(path: Path, encoding: str = "utf-8") -> Any:
    with path.open("r", encoding=encoding) as handle:
        return json.load(handle)
