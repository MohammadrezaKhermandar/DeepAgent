"""Typer + Rich CLI for AI Frontend Builder."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ai_frontend_builder.agents.fake_runner import FakeAgentRunner
from ai_frontend_builder.agents.registry import COORDINATOR_NAME
from ai_frontend_builder.config.settings import get_settings
from ai_frontend_builder.contracts.enums import TodoStatus
from ai_frontend_builder.contracts.models import TodoPlan
from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.skills.loader import SkillLoader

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
        help="Override OPENAI_MODEL for this run (Phase 2+).",
    ),
    mock_model: bool = typer.Option(
        False,
        "--mock-model",
        help="Use deterministic FakeAgentRunner (no API key required).",
    ),
    verbose: bool = typer.Option(False, "--verbose", help="Print extra diagnostics."),
) -> None:
    """Initialize a project workspace and optionally run the mock pipeline."""
    settings = get_settings()
    brief = _read_brief(brief_file, interactive=brief_file is None)

    if not mock_model:
        try:
            resolved_model = settings.require_model(model)
        except ValueError as exc:
            err_console.print(f"[red]{exc}[/red]")
            err_console.print(
                "Phase 1 real orchestration is not wired yet. "
                "Use [bold]--mock-model[/bold] for a local demo run."
            )
            raise typer.Exit(code=2) from exc
        err_console.print(
            "[yellow]Real Deep Agents orchestration ships in Phase 2.[/yellow]\n"
            f"Resolved model would be: [cyan]{resolved_model}[/cyan]\n"
            "Re-run with [bold]--mock-model[/bold] to initialize a mock project now."
        )
        raise typer.Exit(code=2)

    workspace = _workspace(output_dir)
    runner = FakeAgentRunner(workspace)

    project_id: str | None = None
    if project_name:
        try:
            project_id = WorkspaceManager.normalize_project_id(project_name)
        except WorkspaceError:
            project_id = None

    if verbose:
        console.print(f"[dim]workspace_root={workspace.workspace_root}[/dim]")

    result = runner.run_mock_project(
        brief=brief,
        project_name=project_name or "نوآویژن",
        project_id=project_id,
    )

    plan = TodoPlanService(workspace).load(result["project_id"])
    done, total = plan.progress()
    _print_status_panel(
        agent=COORDINATOR_NAME,
        phase=str(plan.current_phase),
        todo_progress=f"{done}/{total}",
        artifact_path="plan/plan.json + specs/* + memory/project-memory.json",
        build_status="not_run (Phase 4)",
        repair_iteration=0,
        output_path=result["workspace"],
    )
    console.print(
        f"[green]Mock project initialized:[/green] [bold]{result['project_id']}[/bold]"
    )


@app.command("resume")
def resume_cmd(
    project_id: str = typer.Argument(..., help="Project id under the workspace root."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
) -> None:
    """Resume support stub — loads plan/memory and shows status (full orchestration in Phase 2)."""
    workspace = _workspace(output_dir)
    _show_project_status(workspace, project_id)
    console.print(
        "[yellow]Phase 1:[/yellow] checkpoint resume is metadata-only. "
        "LangGraph thread resume arrives in Phase 2."
    )


@app.command("status")
def status_cmd(
    project_id: str = typer.Argument(..., help="Project id under the workspace root."),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
) -> None:
    """Show phase, todo progress, and artifact presence for a project."""
    workspace = _workspace(output_dir)
    _show_project_status(workspace, project_id)


def _show_project_status(workspace: WorkspaceManager, project_id: str) -> None:
    try:
        pid = WorkspaceManager.normalize_project_id(project_id)
        root = workspace.project_root(pid)
        if not root.exists():
            raise WorkspaceError(f"Project not found: {pid}")
        plan = TodoPlanService(workspace).load(pid)
    except (WorkspaceError, FileNotFoundError, OSError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    done, total = plan.progress()
    artifacts = workspace.list_artifact_status(pid)
    present = [name for name, ok in artifacts.items() if ok]

    _print_status_panel(
        agent=_current_agent(plan),
        phase=str(plan.current_phase),
        todo_progress=f"{done}/{total}",
        artifact_path=", ".join(present) if present else "(none)",
        build_status="passed" if artifacts.get("build_report") else "not_run",
        repair_iteration=0,
        output_path=str(root),
    )

    table = Table(title="Todos", show_lines=False)
    table.add_column("ID")
    table.add_column("Status")
    table.add_column("Phase")
    for item in plan.items:
        style = "green" if item.status == TodoStatus.DONE else None
        table.add_row(item.id, str(item.status), str(item.phase), style=style)
    console.print(table)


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
