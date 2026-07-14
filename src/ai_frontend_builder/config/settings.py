"""Application settings loaded from environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def repo_root() -> Path:
    """Return the repository root (three levels above this file when installed editable)."""
    return Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration. Model id is never hardcoded in agent code."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str | None = Field(default=None, alias="OPENAI_MODEL")
    workspace_root: Path = Field(default=Path("workspace"), alias="WORKSPACE_ROOT")
    skills_dir: Path | None = Field(default=None, alias="AIFB_SKILLS_DIR")

    # Phase 4 command timeouts (seconds)
    lockfile_timeout_seconds: int = Field(default=180, alias="AIFB_LOCKFILE_TIMEOUT_SECONDS")
    install_timeout_seconds: int = Field(default=600, alias="AIFB_INSTALL_TIMEOUT_SECONDS")
    security_audit_timeout_seconds: int = Field(
        default=180, alias="AIFB_SECURITY_AUDIT_TIMEOUT_SECONDS"
    )
    lint_timeout_seconds: int = Field(default=180, alias="AIFB_LINT_TIMEOUT_SECONDS")
    typecheck_timeout_seconds: int = Field(default=180, alias="AIFB_TYPECHECK_TIMEOUT_SECONDS")
    build_timeout_seconds: int = Field(default=600, alias="AIFB_BUILD_TIMEOUT_SECONDS")
    playwright_install_timeout_seconds: int = Field(
        default=600, alias="AIFB_PLAYWRIGHT_INSTALL_TIMEOUT_SECONDS"
    )
    browser_audit_timeout_seconds: int = Field(
        default=900, alias="AIFB_BROWSER_AUDIT_TIMEOUT_SECONDS"
    )
    preview_startup_timeout_seconds: int = Field(
        default=60, alias="AIFB_PREVIEW_STARTUP_TIMEOUT_SECONDS"
    )
    max_phase5_repair_iterations: int = Field(
        default=2, alias="AIFB_MAX_PHASE5_REPAIR_ITERATIONS"
    )

    source_review_min_score: int = Field(default=80, alias="AIFB_SOURCE_REVIEW_MIN_SCORE")
    final_quality_min_score: int = Field(default=80, alias="AIFB_FINAL_QUALITY_MIN_SCORE")
    max_repair_iterations: int = Field(default=2, alias="AIFB_MAX_REPAIR_ITERATIONS")
    command_output_summary_chars: int = Field(
        default=4000, alias="AIFB_COMMAND_OUTPUT_SUMMARY_CHARS"
    )
    command_output_memory_chars: int = Field(
        default=200_000, alias="AIFB_COMMAND_OUTPUT_MEMORY_CHARS"
    )

    @field_validator(
        "lockfile_timeout_seconds",
        "install_timeout_seconds",
        "security_audit_timeout_seconds",
        "lint_timeout_seconds",
        "typecheck_timeout_seconds",
        "build_timeout_seconds",
        "playwright_install_timeout_seconds",
        "browser_audit_timeout_seconds",
        "preview_startup_timeout_seconds",
    )
    @classmethod
    def _positive_timeout(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Timeouts must be positive.")
        if value > 3600:
            raise ValueError("Timeouts must not exceed 3600 seconds.")
        return value

    @field_validator("source_review_min_score", "final_quality_min_score")
    @classmethod
    def _score_bounds(cls, value: int) -> int:
        if not 0 <= value <= 100:
            raise ValueError("Quality scores must be between 0 and 100.")
        return value

    @field_validator("max_repair_iterations", "max_phase5_repair_iterations")
    @classmethod
    def _repair_cap(cls, value: int) -> int:
        if value < 0 or value > 2:
            raise ValueError("Repair iterations must be between 0 and 2.")
        return value

    def resolve_workspace_root(self, override: Path | str | None = None) -> Path:
        base = Path(override) if override is not None else self.workspace_root
        if not base.is_absolute():
            return (Path.cwd() / base).resolve()
        return base.resolve()

    def resolve_skills_dir(self) -> Path:
        if self.skills_dir is not None:
            path = Path(self.skills_dir)
            return path.resolve() if path.is_absolute() else (Path.cwd() / path).resolve()
        return (repo_root() / "skills").resolve()

    def require_model(self, cli_override: str | None = None) -> str:
        """Return the model id from CLI override or OPENAI_MODEL env."""
        model = cli_override or self.openai_model
        if not model:
            raise ValueError(
                "OPENAI_MODEL is not set. Provide --model or set OPENAI_MODEL in the environment. "
                "See .env.example for the documented default."
            )
        return model

    def timeout_for_command(self, command_type: str) -> int:
        mapping = {
            "install_lockfile": self.lockfile_timeout_seconds,
            "install_dependencies": self.install_timeout_seconds,
            "security_audit": self.security_audit_timeout_seconds,
            "lint": self.lint_timeout_seconds,
            "typecheck": self.typecheck_timeout_seconds,
            "build": self.build_timeout_seconds,
            "playwright_install_chromium": self.playwright_install_timeout_seconds,
            "browser_audit": self.browser_audit_timeout_seconds,
        }
        return mapping[command_type]


def get_settings() -> Settings:
    return Settings()
