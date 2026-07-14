"""Phase 4 verification: safe commands, build, source review, repair."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ai_frontend_builder.verification.pipeline import VerificationService

__all__ = ["VerificationService"]


def __getattr__(name: str):
    if name == "VerificationService":
        from ai_frontend_builder.verification.pipeline import VerificationService as _VS

        return _VS
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
