import shutil
import subprocess

import pytest
from pathspec import GitIgnoreSpec
from typer.testing import CliRunner

from haywire.cli import app
from haywire.models import Project
from haywire.packs.env_rules import unprotected_env_file
from haywire.parsers.gitinfo import find_env_files, git_tracked

runner = CliRunner()


def make(tmp_path, gitignore: str | None, tracked: set[str] | None = None) -> Project:
    env = tmp_path / ".env"
    env.write_text("DB_PASSWORD=x\n")
    spec = GitIgnoreSpec.from_lines(gitignore.splitlines()) if gitignore is not None else None
    return Project(root=tmp_path, env_files=[env], gitignore=spec, git_tracked=tracked)


@pytest.mark.parametrize("gitignore", [".env", ".env*", "/.env", ".env*\n!.env.example"])
def test_ignored_env_ok(tmp_path, gitignore):
    assert unprotected_env_file(make(tmp_path, gitignore)) == []


def test_not_ignored_warns(tmp_path):
    [f] = unprotected_env_file(make(tmp_path, "target/\n*.log\n"))
    assert f.severity.name == "WARN" and "no .gitignore rule" in f.message


def test_missing_gitignore_warns(tmp_path):
    [f] = unprotected_env_file(make(tmp_path, None))
    assert f.severity.name == "WARN" and "no .gitignore" in f.message


def test_tracked_is_error_even_if_ignored(tmp_path):
    [f] = unprotected_env_file(make(tmp_path, ".env", tracked={".env"}))
    assert f.severity.name == "ERROR" and "tracked" in f.message


def test_find_env_files(tmp_path):
    for name in [".env", ".env.production", ".env.example", ".envrc", "notes.txt"]:
        (tmp_path / name).write_text("x\n")
    assert [p.name for p in find_env_files(tmp_path)] == [".env", ".env.production"]


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_git_tracked_real_repo(tmp_path):
    (tmp_path / ".env").write_text("x\n")
    (tmp_path / ".env.local").write_text("x\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", ".env"], cwd=tmp_path, check=True)
    assert git_tracked(tmp_path, [".env", ".env.local"]) == {".env"}


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_git_tracked_not_a_repo_is_unknown(tmp_path):
    (tmp_path / ".env").write_text("x\n")
    assert git_tracked(tmp_path, [".env"]) is None


def test_git_tracked_no_names(tmp_path):
    assert git_tracked(tmp_path, []) == set()


def test_cli_env_only_is_analysed(tmp_path):
    (tmp_path / ".env").write_text("DB_PASSWORD=x\n")
    result = runner.invoke(app, ["check", str(tmp_path)])
    assert result.exit_code == 1 and "HW401" in result.stdout