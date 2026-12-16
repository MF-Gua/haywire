from enum import Enum
from pathlib import Path
from typing import Annotated

import typer

from haywire import report
from haywire.engine import run
from haywire.loader import load_project
from haywire.models import Severity

app = typer.Typer(add_completion=False, help="Check a project for production-readiness mistakes.")


class Format(str, Enum):
    text = "text"
    json = "json"


class MinSeverity(str, Enum):
    info = "info"
    warn = "warn"
    error = "error"


@app.callback()
def main() -> None:
    """Keeps 'check' a real subcommand (Typer collapses single-command apps)."""


@app.command()
def check(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False, resolve_path=True)] = Path("."),
    output_format: Annotated[Format, typer.Option("--format")] = Format.text,
    min_severity: Annotated[MinSeverity, typer.Option("--min-severity")] = MinSeverity.info,
    disable: Annotated[list[str] | None, typer.Option("--disable", help="Rule ID to skip (repeatable)")] = None,
) -> None:
    """Scan PATH and report findings. Exit code: 0 clean, 1 findings, 2 nothing to analyse."""
    project = load_project(path)
    if project.compose is None and project.spring is None and not project.issues:
        typer.echo("No supported files found (looked for Compose and Spring config files).", err=True)
        raise typer.Exit(2)

    threshold = Severity[min_severity.name.upper()]
    findings = [f for f in run(project, frozenset(disable or [])) if f.severity >= threshold]

    render = report.as_json if output_format is Format.json else report.as_text
    typer.echo(render(findings, path))
    raise typer.Exit(1 if findings else 0)