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


class PnpmNotFoundError(AIFBError):
    """pnpm is not available on PATH (and no safe corepack fallback)."""


class CommandSecurityError(AIFBError):
    """Rejected unsafe command, cwd, or executable resolution."""


class CommandTimeoutError(AIFBError):
    """A SafeCommandRunner invocation exceeded its timeout."""


class BuildPipelineError(AIFBError):
    """Phase 4 build pipeline blocked or failed."""


class RepairOwnershipError(AIFBError):
    """Attempted repair of a protected or non-owned file."""


class VerificationBlockedError(AIFBError):
    """Verification cannot proceed (missing tools, stale state, or policy)."""


class PreviewServerError(AIFBError):
    """Next.js preview server failed to start or respond."""


class BrowserAuditError(AIFBError):
    """Phase 5 browser audit failed or produced unusable reports."""
