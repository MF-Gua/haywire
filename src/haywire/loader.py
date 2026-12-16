from pathlib import Path

from haywire.models import Finding, ParseError, Project, Severity
from haywire.parsers.compose import parse_compose
from haywire.parsers.spring import SpringConfig, find_config_files, parse_spring_file
from haywire.parsers.gitinfo import find_env_files, git_tracked, load_gitignore

COMPOSE_NAMES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")


def _issue(exc: ParseError) -> Finding:
    return Finding("HW000", Severity.ERROR, f"Could not analyse file: {exc.message}",
                   exc.path, exc.line, "Fix the file so it can be parsed")


def load_project(root: Path) -> Project:
    project = Project(root=root)
    for name in COMPOSE_NAMES:                    # Compose's own precedence order
        path = root / name
        if path.is_file():
            try:
                project.compose = parse_compose(path)
            except ParseError as exc:
                project.issues.append(_issue(exc))
            break

    paths = find_config_files(root)
    if paths:
        spring = SpringConfig()
        for path in paths:                        # one broken file must not block the others
            try:
                spring.properties.extend(parse_spring_file(path))
                spring.files.append(path)
            except ParseError as exc:
                project.issues.append(_issue(exc))
                
        project.spring = spring

    project.env_files = find_env_files(root)
    if project.env_files:
        project.gitignore = load_gitignore(root)
        project.git_tracked = git_tracked(root, [p.name for p in project.env_files])
    return project