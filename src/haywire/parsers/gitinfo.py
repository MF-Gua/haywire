import subprocess
from pathlib import Path

from pathspec import GitIgnoreSpec

EXAMPLE_SUFFIXES = (".example", ".sample", ".template", ".dist")


def find_env_files(root: Path) -> list[Path]:
    """.env and .env.<something> in the project root, excluding example/template files."""
    return sorted(
        p for p in root.iterdir()
        if p.is_file()
        and (p.name == ".env" or p.name.startswith(".env."))
        and not p.name.endswith(EXAMPLE_SUFFIXES)
    )


def load_gitignore(root: Path) -> GitIgnoreSpec | None:
    try:
        lines = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    return GitIgnoreSpec.from_lines(lines)


def git_tracked(root: Path, names: list[str]) -> set[str] | None:
    """Which of these files git tracks. None means 'unknown' (no git installed, or not a repo)."""
    if not names:
        return set()
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--", *names],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return {n for n in result.stdout.split("\0") if n}