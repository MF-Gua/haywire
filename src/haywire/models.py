from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:                      # avoids circular imports
    from pathspec import GitIgnoreSpec
    from haywire.parsers.compose import ComposeFile
    from haywire.parsers.spring import SpringConfig


class Severity(IntEnum):
    INFO = 0
    WARN = 1
    ERROR = 2


@dataclass(frozen=True)
class Located:
    value: str | None
    file: Path
    line: int | None


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: Severity
    message: str
    file: Path
    line: int | None
    fix: str


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    check: Callable[["Project"], list[Finding]]


@dataclass
class Project:
    root: Path
    compose: ComposeFile | None = None
    spring: SpringConfig | None = None
    env_files: list[Path] = field(default_factory=list)
    gitignore: GitIgnoreSpec | None = None
    git_tracked: set[str] | None = None            # None = unknown
    issues: list[Finding] = field(default_factory=list)

    @property
    def has_inputs(self) -> bool:
        return any((self.compose, self.spring, self.env_files, self.issues))

class ParseError(Exception):
    def __init__(self, path: Path, message: str, line: int | None = None):
        super().__init__(message)
        self.path, self.message, self.line = path, message, line