from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError

from haywire.models import ParseError
from haywire.parsers.yaml_utils import item_line, key_line

SKIP_DIRS = {".git", "node_modules", "target", "build", ".venv", "venv", "__pycache__", ".idea"}
_FILENAME = re.compile(r"^application(?:-(?P<profile>[\w.]+))?\.(?:properties|ya?ml)$")
_SEPARATOR = re.compile(r"\s*[=:]\s*|\s+")


def canonical(key: str) -> str:
    """Spring relaxed binding: ddl-auto, ddlAuto and ddl_auto are the same key."""
    return re.sub(r"[-_]", "", key).lower()


@dataclass(frozen=True)
class Property:
    key: str
    value: str
    file: Path
    line: int | None
    profile: str | None          # None = applies to every profile


@dataclass
class SpringConfig:
    files: list[Path] = field(default_factory=list)
    properties: list[Property] = field(default_factory=list)

    def find(self, key: str) -> list[Property]:
        wanted = canonical(key)
        return [p for p in self.properties if canonical(p.key) == wanted]


# ---------- discovery ----------

def find_config_files(root: Path) -> list[Path]:
    """application*.properties|yml|yaml in main resource folders. Test resources are ignored."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        here = Path(dirpath)
        rel = here.relative_to(root).as_posix()
        if not (rel in (".", "config") or rel.endswith(("src/main/resources", "src/main/resources/config"))):
            continue
        found.extend(here / n for n in sorted(filenames) if _FILENAME.match(n))
    return found


# ---------- parsing ----------

def parse_spring_file(path: Path) -> list[Property]:
    match = _FILENAME.match(path.name)
    profile = match.group("profile") if match else None
    if path.suffix == ".properties":
        return _parse_properties(path, profile)
    return _parse_yaml(path, profile)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ParseError(path, f"cannot read file: {exc}") from exc


def _parse_properties(path: Path, profile: str | None) -> list[Property]:
    lines = _read(path).splitlines()
    props: list[Property] = []
    i = 0
    while i < len(lines):
        start = i
        line = lines[i].strip()
        i += 1
        if not line or line[0] in "#!":
            continue
        while line.endswith("\\") and i < len(lines):          # backslash continuation
            line = line[:-1] + lines[i].strip()
            i += 1
        match = _SEPARATOR.search(line)
        key, value = (line[: match.start()], line[match.end():]) if match else (line, "")
        props.append(Property(key, value, path, start + 1, profile))
    return props


def _parse_yaml(path: Path, filename_profile: str | None) -> list[Property]:
    try:
        docs = list(YAML(typ="rt").load_all(_read(path)))
    except YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise ParseError(path, "invalid YAML", mark.line + 1 if mark else None) from exc

    props: list[Property] = []
    for doc in docs:                                           # '---' splits a file into documents
        if not isinstance(doc, CommentedMap):
            continue
        flat: list[tuple[str, str, int | None]] = []
        _flatten(doc, "", flat)
        profile = filename_profile
        for key, value, _ in flat:
            if canonical(key) in ("spring.config.activate.onprofile", "spring.profiles"):
                profile = value                                # per-document profile
        props.extend(Property(k, v, path, line, profile) for k, v, line in flat)
    return props


def _scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _flatten(node: Any, prefix: str, out: list[tuple[str, str, int | None]]) -> None:
    if isinstance(node, CommentedMap):
        for key, value in node.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, (CommentedMap, CommentedSeq)):
                _flatten(value, name, out)
            else:
                out.append((name, _scalar(value), key_line(node, key)))
    elif isinstance(node, CommentedSeq):
        for i, item in enumerate(node):
            name = f"{prefix}[{i}]"
            if isinstance(item, (CommentedMap, CommentedSeq)):
                _flatten(item, name, out)
            else:
                out.append((name, _scalar(item), item_line(node, i)))