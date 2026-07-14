"""Typed exceptions for Phase 2 orchestration."""

from __future__ import annotations


class AIFBError(Exception):
    """Base application error."""


class InvalidProjectStateError(AIFBError):
    """Project metadata or workspace is in an unusable state."""


class MissingArtifactError(AIFBError):
    """A required artifact path is missing."""


class InvalidArtifactError(AIFBError):
    """Artifact content failed Pydantic or semantic validation."""


class DelegationFailureError(AIFBError):
    """Sub-agent delegation failed or returned an unusable result."""


class CheckpointFailureError(AIFBError):
    """Checkpoint persistence or restore failed."""


class ResumeFailureError(AIFBError):
    """Resume could not proceed with the stored thread."""


class RetryExhaustionError(AIFBError):
    """An agent exceeded its configured retry budget."""


class UnsupportedModelConfigError(AIFBError):
    """Model / API configuration is missing or unsupported."""
