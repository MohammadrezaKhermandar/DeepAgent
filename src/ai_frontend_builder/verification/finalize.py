"""FinalizationService — final reports, memory, todos, context."""

from __future__ import annotations

from ai_frontend_builder.context.summary import ContextSummaryService
from ai_frontend_builder.contracts.enums import TodoStatus, WorkflowPhase
from ai_frontend_builder.contracts.models import (
    BuildReport,
    FinalReport,
    FinalValidationReport,
    ProjectMemory,
    RepairReport,
    SourceReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.tools.event_logger import EventLogger


class FinalizationService:
    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace
        self.plans = TodoPlanService(workspace)
        self.memory_store = ProjectMemoryStore(workspace)
        self.context = ContextSummaryService(workspace)

    def finalize(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str | None,
        build: BuildReport | None,
        review: SourceReviewReport | None,
        repair: RepairReport | None,
        product_name: str,
        skipped_verification: bool = False,
        browser_audit_passed: bool | None = None,
        final_quality_approved: bool | None = None,
    ) -> FinalValidationReport:
        pid = WorkspaceManager.normalize_project_id(project_id)
        logger = EventLogger(
            self.workspace, pid, run_id=run_id, thread_id=thread_id
        )

        build_passed = bool(build and build.succeeded)
        review_approved = bool(review and review.approved)
        repair_iterations = repair.iterations_used if repair else 0
        remaining_blocking = review.blocking_count if review else 0

        success = (
            not skipped_verification
            and build_passed
            and review_approved
            and remaining_blocking == 0
        )

        report_paths = {
            "build_report": "reports/build-report.json",
            "source_review_report": "reports/source-review-report.json",
            "repair_report": "reports/repair-report.json",
            "final_validation_report": "reports/final-validation-report.json",
            "static_validation": "reports/static-validation.json",
            "dependency_security_report": "reports/dependency-security-report.json",
            "browser_audit_report": "reports/browser-audit-report.json",
            "accessibility_report": "reports/browser/accessibility-report.json",
            "seo_report": "reports/browser/seo-report.json",
            "final_quality_review": "reports/final-quality-review.json",
            "final_delivery_report": "reports/final-delivery-report.json",
        }
        message = (
            "Verification completed successfully."
            if success
            else (
                "Verification skipped; project is not completed."
                if skipped_verification
                else "Verification failed or review not approved."
            )
        )

        final = FinalValidationReport(
            project_id=pid,
            run_id=run_id,
            success=success,
            build_passed=build_passed,
            source_review_approved=review_approved,
            repair_iterations_used=repair_iterations,
            remaining_blocking_findings=remaining_blocking,
            browser_audit_passed=browser_audit_passed,
            final_quality_approved=final_quality_approved,
            report_paths=report_paths,
            message=message,
            created_at=utc_now(),
        )
        self.workspace.write_json(
            pid, "reports/final-validation-report.json", to_json_dict(final)
        )

        legacy = FinalReport(
            project_id=pid,
            success=success,
            product_name=product_name,
            summary=message,
            output_path=str(self.workspace.path_generated_app(pid)),
            build_passed=build_passed,
            review_blocking_remaining=remaining_blocking,
            repair_iterations_used=repair_iterations,
            artifact_paths=report_paths,
            created_at=utc_now(),
        )
        self.workspace.write_json(pid, "reports/final-report.json", to_json_dict(legacy))
        self.workspace.write_text(
            pid,
            "reports/final-report.md",
            (
                f"# Final Report — `{pid}`\n\n"
                f"- success: {success}\n"
                f"- build_passed: {build_passed}\n"
                f"- source_review_approved: {review_approved}\n"
                f"- repair_iterations_used: {repair_iterations}\n"
                f"- remaining_blocking: {remaining_blocking}\n"
                f"- message: {message}\n"
            ),
        )

        plan = self.plans.load(pid)
        if build_passed:
            self.plans.transition(
                plan,
                "validation",
                TodoStatus.DONE,
                artifact_path="reports/build-report.json",
                phase=WorkflowPhase.VALIDATION,
            )
        elif not skipped_verification:
            self.plans.transition(
                plan,
                "validation",
                TodoStatus.FAILED,
                error=build.failure.message if build and build.failure else "build failed",
                phase=WorkflowPhase.VALIDATION,
            )

        if repair and repair.iterations_used:
            status = TodoStatus.DONE if repair.succeeded else TodoStatus.FAILED
            self.plans.transition(
                plan,
                "repair",
                status,
                artifact_path="reports/repair-report.json",
                phase=WorkflowPhase.REPAIR,
                error=None if repair.succeeded else repair.stop_reason,
            )
        elif review_approved:
            self.plans.transition(
                plan,
                "repair",
                TodoStatus.SKIPPED,
                error="No repair required",
                phase=WorkflowPhase.REPAIR,
            )

        self.plans.transition(
            plan,
            "final-report",
            TodoStatus.DONE if success else TodoStatus.FAILED,
            artifact_path="reports/final-validation-report.json",
            phase=WorkflowPhase.FINAL_REPORT,
        )

        memory = self.memory_store.load(pid)
        memory.last_run_id = run_id
        memory.current_phase = (
            WorkflowPhase.COMPLETED if success else WorkflowPhase.FAILED
        )
        memory.artifact_refs["build_report"] = "reports/build-report.json"
        memory.artifact_refs["source_review_report"] = "reports/source-review-report.json"
        memory.artifact_refs["final_validation_report"] = (
            "reports/final-validation-report.json"
        )
        memory.artifact_refs["dependency_security_report"] = (
            "reports/dependency-security-report.json"
        )
        if self.workspace.exists(pid, "reports/browser-audit-report.json"):
            memory.artifact_refs["browser_audit_report"] = (
                "reports/browser-audit-report.json"
            )
        if self.workspace.exists(pid, "reports/browser/accessibility-report.json"):
            memory.artifact_refs["accessibility_report"] = (
                "reports/browser/accessibility-report.json"
            )
        if self.workspace.exists(pid, "reports/browser/seo-report.json"):
            memory.artifact_refs["seo_report"] = "reports/browser/seo-report.json"
        if self.workspace.exists(pid, "reports/final-quality-review.json"):
            memory.artifact_refs["final_quality_review"] = (
                "reports/final-quality-review.json"
            )
        if self.workspace.exists(pid, "reports/final-delivery-report.json"):
            memory.artifact_refs["final_delivery_report"] = (
                "reports/final-delivery-report.json"
            )
        if "code-review" not in memory.completed_agents and review is not None:
            memory.completed_agents.append("code-review")
        self.memory_store.save(memory)

        self.context.write(
            pid,
            product_name=product_name,
            plan=plan,
            memory=memory,
            blockers=[] if success else [message],
            next_stage=None if success else "repair",
        )

        logger.append(
            "final_validation_completed",
            metadata={"success": success, "message": message},
        )
        logger.append(
            "verification_completed" if success else "verification_failed",
            metadata={"success": success},
        )
        return final


def product_name_from_memory(memory: ProjectMemory, fallback: str) -> str:
    for decision in memory.stable_decisions:
        if decision.startswith("product_name="):
            return decision.split("=", 1)[1]
    return fallback
