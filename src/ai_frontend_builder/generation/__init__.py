"""Phase 3 generation package."""

from ai_frontend_builder.generation.service import GenerationService
from ai_frontend_builder.generation.writer import PROTECTED_FILES, GeneratedAppWriter

__all__ = ["GeneratedAppWriter", "GenerationService", "PROTECTED_FILES"]
