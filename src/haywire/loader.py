from pathlib import Path

from haywire.models import Finding, ParseError, Project, Severity
from haywire.parsers.compose import parse_compose

COMPOSE_NAMES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")


def load_project(root: Path) -> Project:
    project = Project(root=root)
    for name in COMPOSE_NAMES:                    # Compose's own precedence order
        path = root / name
        if path.is_file():
            try:
                project.compose = parse_compose(path)
            except ParseError as exc:
                project.issues.append(Finding(
                    "HW000", Severity.ERROR, f"Could not analyse file: {exc.message}",
                    exc.path, exc.line, "Fix the file so it can be parsed",
                ))
            break
    return project