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


class ProjectStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING = "waiting"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REPAIRING = "repairing"
