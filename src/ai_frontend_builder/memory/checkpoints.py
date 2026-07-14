"""Project-scoped LangGraph SQLite checkpointer lifecycle."""

from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path
from types import TracebackType

from langgraph.checkpoint.sqlite import SqliteSaver

from ai_frontend_builder.errors import CheckpointFailureError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager

CHECKPOINT_RELATIVE = "memory/checkpoints.sqlite3"


class CheckpointRepository:
    """Open/close a project SQLite checkpointer without a global connection."""

    def __init__(self, workspace: WorkspaceManager, project_id: str) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self._conn: sqlite3.Connection | None = None
        self._saver: SqliteSaver | None = None

    @property
    def db_path(self) -> Path:
        return self.workspace.resolve_path(self.project_id, CHECKPOINT_RELATIVE)

    def open(self) -> SqliteSaver:
        if self._saver is not None:
            return self._saver
        try:
            path = self.db_path
            path.parent.mkdir(parents=True, exist_ok=True)
            # check_same_thread=False required by LangGraph SqliteSaver.
            self._conn = sqlite3.connect(str(path), check_same_thread=False)
            self._saver = SqliteSaver(self._conn)
            self._saver.setup()
            return self._saver
        except Exception as exc:  # noqa: BLE001
            self.close()
            raise CheckpointFailureError(
                f"Failed to open checkpointer for {self.project_id}: {exc}"
            ) from exc

    def close(self) -> None:
        self._saver = None
        if self._conn is not None:
            with contextlib.suppress(Exception):
                self._conn.close()
            self._conn = None

    def __enter__(self) -> SqliteSaver:
        return self.open()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
