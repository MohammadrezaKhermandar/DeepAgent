"""Application settings loaded from environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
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
    )

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str | None = Field(default=None, alias="OPENAI_MODEL")
    workspace_root: Path = Field(default=Path("workspace"), alias="WORKSPACE_ROOT")
    skills_dir: Path | None = Field(default=None, alias="AIFB_SKILLS_DIR")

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


def get_settings() -> Settings:
    return Settings()
