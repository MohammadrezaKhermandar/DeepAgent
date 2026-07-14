"""Typer + Rich CLI for AI Frontend Builder."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ai_frontend_builder.agents.registry import COORDINATOR_NAME
from ai_frontend_builder.config.settings import get_settings
from ai_frontend_builder.contracts.enums import TodoStatus
from ai_frontend_builder.contracts.models import TodoPlan
from ai_frontend_builder.coordinator.service import CoordinatorService, abbreviate_id
from ai_frontend_builder.errors import (
    AIFBError,
    PnpmNotFoundError,
    ResumeFailureError,
    UnsupportedModelConfigError,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.skills.loader import SkillLoader
from ai_frontend_builder.verification.audit_pipeline import AuditService, Phase5FinalizeService
from ai_frontend_builder.verification.pipeline import VerificationService

console = Console()
err_console = Console(stderr=True)

app = typer.Typer(
    name="aifb",
    help="AI Frontend Builder — Persian-first Deep Agent for Next.js generation.",
    no_args_is_help=True,
    add_completion=False,
)
skills_app = typer.Typer(help="Discoverable skill commands.")
app.add_typer(skills_app, name="skills")


def _workspace(output_dir: Path | None) -> WorkspaceManager:
    settings = get_settings()
    root = settings.resolve_workspace_root(output_dir)
    return WorkspaceManager(root)


def _print_status_panel(
    *,
    agent: str,
    phase: str,
    todo_progress: str,
    artifact_path: str,
    build_status: str,
    repair_iteration: int,
    output_path: str,
    thread_id: str | None = None,
    last_run_id: str | None = None,
) -> None:
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("key", style="cyan")
    table.add_column("value")
    table.add_row("Agent", agent)
    table.add_row("Phase", phase)
    table.add_row("Todo progress", todo_progress)
    table.add_row("Artifact", artifact_path)
    table.add_row("Build status", build_status)
    table.add_row("Repair iteration", str(repair_iteration))
    table.add_row("Thread", abbreviate_id(thread_id))
    table.add_row("Last run", abbreviate_id(last_run_id))
    table.add_row("Output path", output_path)
    console.print(Panel(table, title="AI Frontend Builder", border_style="green"))


def _read_brief(brief_file: Path | None, interactive: bool) -> str:
    if brief_file is not None:
        if not brief_file.is_file():
            raise typer.BadParameter(f"Brief file not found: {brief_file}")
        return brief_file.read_text(encoding="utf-8").strip()

    if not interactive:
        raise typer.BadParameter("Provide --brief-file or run interactively without piping.")

    console.print("[bold]شرح پروژه را وارد کنید (فارسی یا انگلیسی).[/bold]")
    console.print("برای پایان ورودی، یک خط خالی بفرستید:")
    lines: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line == "" and lines:
            break
        lines.append(line)
    brief = "\n".join(lines).strip()
    if not brief:
        raise typer.BadParameter("Brief cannot be empty.")
    return brief


def _build_status_from_snapshot(snap) -> str:
    parts = []
    if snap.install_status:
        parts.append(f"install={snap.install_status}")
    if snap.lint_status:
        parts.append(f"lint={snap.lint_status}")
    if snap.typecheck_status:
        parts.append(f"typecheck={snap.typecheck_status}")
    if snap.build_status:
        parts.append(f"build={snap.build_status}")
    return ", ".join(parts) if parts else "not_run"


@app.command("build")
def build_cmd(
    brief_file: Path | None = typer.Option(
        None,
        "--brief-file",
        help="Path to a Markdown/text brief file.",
    ),
    project_name: str | None = typer.Option(
        None,
        "--project-name",
        help="Human-readable project name (also used as id when valid).",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output-dir",
        help="Workspace root directory (default: WORKSPACE_ROOT or ./workspace).",
    ),
    model: str | None = typer.Option(
        None,
        "--model",
        help="Override OPENAI_MODEL for this run.",
    ),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Use deterministic scripted models on the real Deep Agent graph (no API key).",
    ),
    regenerate: bool = typer.Option(
        False,
        "--regenerate",
        help="Regenerate agent-owned product files (preserves protected scaffold).",
    ),
    skip_generation: bool = typer.Option(
        False,
        "--skip-generation",
        help="Stop after Phase 2 specs (do not generate Next.js sources).",
    ),
    skip_verification: bool = typer.Option(
        False,
        "--skip-verification",
        help="Stop after Phase 3 generation (do not run pnpm/build/review).",
    ),
    no_repair: bool = typer.Option(
        False,
        "--no-repair",
        help="Fail instead of repairing agent-owned sources after review.",
    ),
    max_repair_iterations: int = typer.Option(
        2,
        "--max-repair-iterations",
        min=0,
        max=2,
        help="Maximum repair iterations (0–2).",
    ),
    verbose: bool = typer.Option(False, "--verbose", help="Print extra diagnostics."),
) -> None:
    """Create a project and run through Phase 4 verification by default."""
    settings = get_settings()
    brief = _read_brief(brief_file, interactive=brief_file is None)
    workspace = _workspace(output_dir)

    project_id: str | None = None
    if project_name:
        try:
            project_id = WorkspaceManager.normalize_project_id(project_name)
        except WorkspaceError:
            project_id = None

    if verbose:
        console.print(f"[dim]workspace_root={workspace.workspace_root}[/dim]")
        console.print(f"[dim]mock_model={mock_model}[/dim]")

    service = CoordinatorService(
        workspace,
        settings=settings,
        mock_model=mock_model,
        model_name=model,
        include_generation=not skip_generation,
        regenerate=regenerate,
        include_verification=not skip_generation and not skip_verification,
        allow_repair=not no_repair,
        max_repair_iterations=max_repair_iterations,
    )
    try:
        result = service.build(
            brief=brief,
            project_name=project_name or "نوآویژن",
            project_id=project_id,
        )
    except UnsupportedModelConfigError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc
    except PnpmNotFoundError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    except (AIFBError, WorkspaceError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    plan = TodoPlanService(workspace).load(result.project_id)
    done, total = plan.progress()
    artifact = "specs/* + reports/* + memory/*"
    if result.generated_app_path:
        artifact += " + generated-app/"
    build_label = "skipped" if skip_verification else (
        "passed" if result.verification_passed else "failed/not_run"
    )
    _print_status_panel(
        agent=COORDINATOR_NAME,
        phase=str(plan.current_phase),
        todo_progress=f"{done}/{total}",
        artifact_path=artifact,
        build_status=build_label,
        repair_iteration=result.repair_iterations,
        output_path=result.generated_app_path or result.workspace,
        thread_id=result.thread_id,
        last_run_id=result.run_id,
    )
    if result.success:
        console.print(
            f"[green]Run completed:[/green] [bold]{result.project_id}[/bold]"
            f" (mock={result.mock_model}, real_graph={result.used_real_graph}, "
            f"generation={result.generation_passed}, verification={result.verification_passed})"
        )
    else:
        err_console.print(
            f"[red]Run failed:[/red] [bold]{result.project_id}[/bold]\n"
            f"{result.message}"
        )
        raise typer.Exit(code=1)


@app.command("generate")
def generate_cmd(
    project_id: str = typer.Argument(..., help="Existing project id with Phase 2 specs."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    model: str | None = typer.Option(None, "--model"),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Generate with scripted models on the real Deep Agent graph.",
    ),
    regenerate: bool = typer.Option(
        False,
        "--regenerate",
        help="Regenerate agent-owned product files.",
    ),
) -> None:
    """Generate generated-app/ from validated Phase 2 artifacts (no Node commands)."""
    settings = get_settings()
    workspace = _workspace(output_dir)
    service = CoordinatorService(
        workspace,
        settings=settings,
        mock_model=mock_model,
        model_name=model,
        include_generation=True,
        regenerate=regenerate,
        include_verification=False,
    )
    try:
        result = service.generate(project_id, regenerate=regenerate)
    except (ResumeFailureError, UnsupportedModelConfigError, AIFBError, WorkspaceError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    _print_status_panel(
        agent="frontend-developer",
        phase="frontend_development",
        todo_progress="n/a",
        artifact_path=result.generated_app_path or "generated-app/",
        build_status="not_run (generate only)",
        repair_iteration=0,
        output_path=result.generated_app_path or result.workspace,
        thread_id=result.thread_id,
        last_run_id=result.run_id,
    )
    if result.success:
        console.print(
            f"[green]Generation completed:[/green] routes={result.routes_count} "
            f"files={result.files_count}"
        )
    else:
        err_console.print(f"[red]Generation failed:[/red] {result.message}")
        raise typer.Exit(code=1)


@app.command("verify")
def verify_cmd(
    project_id: str = typer.Argument(..., help="Existing project with generated-app/."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    model: str | None = typer.Option(None, "--model"),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Use scripted models for source review / repair delegation.",
    ),
    no_repair: bool = typer.Option(
        False,
        "--no-repair",
        help="Report failure instead of repairing sources.",
    ),
    max_repair_iterations: int = typer.Option(
        2,
        "--max-repair-iterations",
        min=0,
        max=2,
        help="Maximum repair iterations (0–2).",
    ),
    skip_verification: bool = typer.Option(
        False,
        "--skip-verification",
        help="Do not claim completion; records skipped verification.",
    ),
) -> None:
    """Validate an existing generated app: install, lint, typecheck, build, review, repair."""
    settings = get_settings()
    workspace = _workspace(output_dir)
    service = VerificationService(
        workspace,
        settings=settings,
        mock_model=mock_model,
        allow_repair=not no_repair,
        max_repair_iterations=max_repair_iterations,
    )
    _ = model  # reserved for real OpenAI source-review wiring
    try:
        result = service.verify(
            project_id,
            skip_verification=skip_verification,
        )
    except (AIFBError, WorkspaceError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    build_label = "skipped" if result.skipped_verification else (
        "passed" if result.build and result.build.succeeded else "failed"
    )
    repair_iters = result.repair.iterations_used if result.repair else 0
    _print_status_panel(
        agent=COORDINATOR_NAME,
        phase="validation" if not result.success else "completed",
        todo_progress="n/a",
        artifact_path="reports/build-report.json",
        build_status=build_label,
        repair_iteration=repair_iters,
        output_path=str(workspace.path_generated_app(result.project_id)),
        last_run_id=result.run_id,
    )
    if result.success:
        console.print(f"[green]Verification completed:[/green] {result.project_id}")
    else:
        err_console.print(f"[red]Verification failed:[/red] {result.message}")
        raise typer.Exit(code=1)


@app.command("resume")
def resume_cmd(
    project_id: str = typer.Argument(..., help="Project id under the workspace root."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    model: str | None = typer.Option(None, "--model"),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Resume with scripted models on the real Deep Agent graph.",
    ),
    regenerate: bool = typer.Option(
        False,
        "--regenerate",
        help="Regenerate agent-owned product files during resume.",
    ),
    skip_verification: bool = typer.Option(
        False,
        "--skip-verification",
        help="Resume generation only; skip Phase 4.",
    ),
    no_repair: bool = typer.Option(False, "--no-repair"),
    max_repair_iterations: int = typer.Option(2, "--max-repair-iterations", min=0, max=2),
) -> None:
    """Resume from failed build/repair using persisted evidence (not todo status alone)."""
    settings = get_settings()
    workspace = _workspace(output_dir)
    service = CoordinatorService(
        workspace,
        settings=settings,
        mock_model=mock_model,
        model_name=model,
        include_generation=True,
        regenerate=regenerate,
        include_verification=not skip_verification,
        allow_repair=not no_repair,
        max_repair_iterations=max_repair_iterations,
    )
    try:
        result = service.resume(project_id)
    except (ResumeFailureError, UnsupportedModelConfigError, AIFBError, WorkspaceError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    plan = TodoPlanService(workspace).load(result.project_id)
    done, total = plan.progress()
    _print_status_panel(
        agent=COORDINATOR_NAME,
        phase=str(plan.current_phase),
        todo_progress=f"{done}/{total}",
        artifact_path=result.generated_app_path or "specs/* + reports/*",
        build_status=(
            "passed" if result.verification_passed else "failed/not_run"
        ),
        repair_iteration=result.repair_iterations,
        output_path=result.generated_app_path or result.workspace,
        thread_id=result.thread_id,
        last_run_id=result.run_id,
    )
    if result.success:
        console.print(f"[green]Resume completed:[/green] [bold]{result.project_id}[/bold]")
    else:
        err_console.print(f"[red]Resume failed:[/red] {result.message}")
        raise typer.Exit(code=1)


@app.command("audit")
def audit_cmd(
    project_id: str = typer.Argument(..., help="Existing project with successful Phase 4 build."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Use scripted models for downstream quality review (audit itself is deterministic).",
    ),
    no_repair: bool = typer.Option(
        True,
        "--no-repair/--repair",
        help="Audit never repairs by default; --repair is ignored for audit-only runs.",
    ),
    headed: bool = typer.Option(False, "--headed", help="Run Playwright in headed mode."),
    keep_traces: bool = typer.Option(
        False, "--keep-traces", help="Retain Playwright trace files."
    ),
    fake_playwright: bool = typer.Option(
        False,
        "--fake-playwright",
        help="Use fake Playwright runner (tests/demo without Chromium).",
    ),
) -> None:
    """Run Phase 5 browser audit (requires successful build). Always stops preview."""
    _ = mock_model, no_repair  # audit CLI does not repair or delegate review
    workspace = _workspace(output_dir)
    service = AuditService(
        workspace,
        fake_playwright=fake_playwright,
        headed=headed,
        keep_traces=keep_traces,
        allow_repair=False,
    )
    try:
        result = service.audit(project_id)
    except (AIFBError, WorkspaceError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    audit_label = (
        "passed" if result.succeeded else "failed"
    )
    _print_status_panel(
        agent=COORDINATOR_NAME,
        phase="browser_audit",
        todo_progress="n/a",
        artifact_path=result.report_paths.get(
            "browser_audit_report", "reports/browser-audit-report.json"
        ),
        build_status=audit_label,
        repair_iteration=0,
        output_path=str(workspace.path_generated_app(result.project_id)),
        last_run_id=result.run_id,
    )
    if result.succeeded:
        console.print(f"[green]Browser audit completed:[/green] {result.project_id}")
    else:
        err_console.print(f"[red]Browser audit failed:[/red] {result.message}")
        raise typer.Exit(code=1)


@app.command("finalize")
def finalize_cmd(
    project_id: str = typer.Argument(..., help="Existing project with successful Phase 4 build."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Use scripted models for final quality review / repair delegation.",
    ),
    no_repair: bool = typer.Option(
        False,
        "--no-repair",
        help="Skip Phase 5 repair loop after quality review.",
    ),
    headed: bool = typer.Option(False, "--headed", help="Run Playwright in headed mode."),
    keep_traces: bool = typer.Option(
        False, "--keep-traces", help="Retain Playwright trace files."
    ),
    fake_playwright: bool = typer.Option(
        False,
        "--fake-playwright",
        help="Use fake Playwright runner (tests/demo without Chromium).",
    ),
) -> None:
    """Phase 5 finalize: build check, audit, quality review, optional repair, delivery."""
    settings = get_settings()
    workspace = _workspace(output_dir)
    service = Phase5FinalizeService(
        workspace,
        settings=settings,
        mock_model=mock_model,
        fake_playwright=fake_playwright,
        headed=headed,
        keep_traces=keep_traces,
        allow_repair=not no_repair,
    )
    try:
        result = service.finalize(project_id)
    except (AIFBError, WorkspaceError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    build_label = "passed" if result.build and result.build.succeeded else "failed"
    audit_label = (
        "passed"
        if result.browser_audit and result.browser_audit.succeeded
        else "failed/not_run"
    )
    _print_status_panel(
        agent=COORDINATOR_NAME,
        phase="final_delivery" if result.success else "phase5_failed",
        todo_progress="n/a",
        artifact_path="reports/final-delivery-report.json",
        build_status=f"{build_label}, audit={audit_label}",
        repair_iteration=result.phase5_repair_iterations,
        output_path=str(workspace.path_generated_app(result.project_id)),
        last_run_id=result.run_id,
    )
    if result.success:
        console.print(
            f"[green]Phase 5 finalize completed:[/green] {result.project_id} "
            f"(quality_approved={result.quality.approved if result.quality else False})"
        )
    else:
        err_console.print(f"[red]Phase 5 finalize failed:[/red] {result.message}")
        raise typer.Exit(code=1)


@app.command("status")
def status_cmd(
    project_id: str = typer.Argument(..., help="Project id under the workspace root."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
) -> None:
    """Show phase, validation, build, review, and repair status (no model or Node)."""
    workspace = _workspace(output_dir)
    service = CoordinatorService(workspace, mock_model=True, include_verification=False)
    try:
        snap = service.status(project_id)
    except (AIFBError, WorkspaceError, FileNotFoundError, OSError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    present = [k for k, v in snap.artifact_validation.items() if v == "valid"]
    _print_status_panel(
        agent=_current_agent_from_workspace(workspace, snap.project_id),
        phase=snap.current_phase,
        todo_progress=f"{snap.todo_done}/{snap.todo_total}",
        artifact_path=", ".join(present) if present else "(none valid)",
        build_status=_build_status_from_snapshot(snap),
        repair_iteration=snap.repair_iteration,
        output_path=snap.workspace,
        thread_id=snap.thread_id,
        last_run_id=snap.last_run_id,
    )

    table = Table(title="Todos", show_lines=False)
    table.add_column("ID")
    table.add_column("Status")
    table.add_column("Phase")
    plan = TodoPlanService(workspace).load(snap.project_id)
    for item in plan.items:
        style = "green" if item.status == TodoStatus.DONE else None
        table.add_row(item.id, str(item.status), str(item.phase), style=style)
    console.print(table)

    agents = Table(title="Agents")
    agents.add_column("Completed")
    agents.add_column("Failed")
    agents.add_row(
        ", ".join(snap.completed_agents) or "(none)",
        ", ".join(snap.failed_agents) or "(none)",
    )
    console.print(agents)

    if snap.blockers:
        console.print("[yellow]Blockers:[/yellow]")
        for blocker in snap.blockers:
            console.print(f"- {blocker}")

    gen = Table(title="Generation")
    gen.add_column("Field")
    gen.add_column("Value")
    gen.add_row("State", snap.generation_state)
    gen.add_row("Routes", str(snap.routes_generated))
    gen.add_row("Files", str(snap.files_generated))
    gen.add_row("Manifest", "yes" if snap.manifest_present else "no")
    gen.add_row(
        "Static validation",
        "n/a"
        if snap.static_validation_passed is None
        else ("passed" if snap.static_validation_passed else "failed"),
    )
    gen.add_row("Blocking findings", str(snap.blocking_findings))
    gen.add_row("generated-app", snap.generated_app_path or "(none)")
    console.print(gen)

    ver = Table(title="Verification (Phase 4)")
    ver.add_column("Field")
    ver.add_column("Value")
    ver.add_row("Install", snap.install_status or "not_run")
    ver.add_row("Lint", snap.lint_status or "not_run")
    ver.add_row("Typecheck", snap.typecheck_status or "not_run")
    ver.add_row("Build", snap.build_status or "not_run")
    ver.add_row("Source review", snap.source_review_status or "not_run")
    ver.add_row("Repair iteration", str(snap.repair_iteration))
    ver.add_row("Remaining blockers", str(snap.remaining_blockers))
    ver.add_row(
        "Final approval",
        "approved"
        if snap.final_approved
        else ("rejected" if snap.final_approved is False else "n/a"),
    )
    ver.add_row("Build report", snap.build_report_path or "(none)")
    ver.add_row("Source review report", snap.source_review_report_path or "(none)")
    console.print(ver)


def _current_agent_from_workspace(workspace: WorkspaceManager, project_id: str) -> str:
    plan = TodoPlanService(workspace).load(project_id)
    return _current_agent(plan)


def _current_agent(plan: TodoPlan) -> str:
    for item in plan.items:
        if item.status == TodoStatus.IN_PROGRESS and item.agent:
            return item.agent
    for item in reversed(plan.items):
        if item.status == TodoStatus.DONE and item.agent:
            return item.agent
    return COORDINATOR_NAME


@skills_app.command("list")
def skills_list_cmd() -> None:
    """List installed discoverable skills."""
    settings = get_settings()
    loader = SkillLoader(settings.resolve_skills_dir())
    skills = loader.list_skills()
    if not skills:
        console.print("[yellow]No skills found.[/yellow]")
        raise typer.Exit(code=0)

    table = Table(title="Installed skills")
    table.add_column("Name", style="cyan")
    table.add_column("Version")
    table.add_column("Description")
    table.add_column("Tags")
    for meta in skills:
        table.add_row(
            meta.name,
            meta.version,
            meta.description,
            ", ".join(meta.tags),
        )
    console.print(table)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
