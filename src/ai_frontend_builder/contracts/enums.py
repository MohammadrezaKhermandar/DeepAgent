"""Strict enumerations for AI Frontend Builder contracts."""

from enum import StrEnum


class Direction(StrEnum):
    RTL = "rtl"
    LTR = "ltr"


class LanguageCode(StrEnum):
    FA = "fa"
    EN = "en"


class TodoStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class WorkflowPhase(StrEnum):
    INIT = "init"
    PRODUCT_ANALYSIS = "product_analysis"
    DESIGN_SYSTEM = "design_system"
    COLOR_BRANDING = "color_branding"
    UI_COMPONENTS = "ui_components"
    ANIMATION = "animation"
    FRONTEND_DEVELOPMENT = "frontend_development"
    VALIDATION = "validation"
    CODE_REVIEW = "code_review"
    REPAIR = "repair"
    FINAL_REPORT = "final_report"
    COMPLETED = "completed"
    FAILED = "failed"


class ReviewSeverity(StrEnum):
    BLOCKING = "blocking"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class BuildCheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_RUN = "not_run"


class BuildCommandType(StrEnum):
    """Closed allowlist of Phase 4 commands. Agents never supply argv."""

    INSTALL_LOCKFILE = "install_lockfile"
    INSTALL_DEPENDENCIES = "install_dependencies"
    SECURITY_AUDIT = "security_audit"
    LINT = "lint"
    TYPECHECK = "typecheck"
    BUILD = "build"


class BuildStage(StrEnum):
    PREFLIGHT = "preflight"
    LOCKFILE = "lockfile"
    INSTALL = "install"
    SECURITY_AUDIT = "security_audit"
    LINT = "lint"
    TYPECHECK = "typecheck"
    BUILD = "build"
    SOURCE_REVIEW = "source_review"
    REPAIR = "repair"
    FINAL = "final"


class FileOwner(StrEnum):
    PROTECTED = "protected"
    AGENT = "agent"
    TEMPLATE = "template"


class ReviewKind(StrEnum):
    SPECIFICATION = "specification"
    SOURCE_CODE = "source_code"


class ProjectStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING = "waiting"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REPAIRING = "repairing"
