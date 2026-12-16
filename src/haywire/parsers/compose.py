from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError

from haywire.models import Located, ParseError

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@dataclass(frozen=True)
class Port:
    host_ip: str | None
    published: str | None      # None -> Docker picks a random host port
    target: str
    protocol: str
    line: int | None

    @property
    def is_public(self) -> bool:
        """Reachable from outside this machine (not bound to loopback)."""
        return self.host_ip not in LOOPBACK


@dataclass(frozen=True)
class Service:
    name: str
    line: int | None
    image: Located | None
    has_build: bool
    ports: list[Port]
    environment: dict[str, Located]
    depends_on: dict[str, str | None]    # service name -> condition (None if list form)
    has_healthcheck: bool
    restart: str | None


@dataclass(frozen=True)
class ComposeFile:
    path: Path
    services: dict[str, Service] = field(default_factory=dict)


def parse_compose(path: Path) -> ComposeFile:
    try:
        data = YAML(typ="rt").load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise ParseError(path, f"cannot read file: {exc}") from exc
    except YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise ParseError(path, "invalid YAML", mark.line + 1 if mark else None) from exc

    services_node = data.get("services") if isinstance(data, CommentedMap) else None
    if not isinstance(services_node, CommentedMap):
        raise ParseError(path, "no 'services' mapping found")

    services = {
        str(name): _parse_service(str(name), raw, services_node, path)
        for name, raw in services_node.items()
        if isinstance(raw, CommentedMap)          # skips empty/odd entries
    }
    return ComposeFile(path, services)


def _parse_service(name: str, raw: CommentedMap, services_node: CommentedMap, path: Path) -> Service:
    image = raw.get("image")
    return Service(
        name=name,
        line=_key_line(services_node, name),
        image=Located(str(image), path, _key_line(raw, "image")) if image else None,
        has_build="build" in raw,
        ports=_parse_ports(raw.get("ports"), path),
        environment=_parse_env(raw.get("environment"), path),
        depends_on=_parse_depends_on(raw.get("depends_on")),
        has_healthcheck=_has_healthcheck(raw.get("healthcheck")),
        restart=str(raw["restart"]) if raw.get("restart") else None,
    )


# ---------- ports ----------

def _parse_ports(raw: Any, path: Path) -> list[Port]:
    if not isinstance(raw, CommentedSeq):
        return []
    ports = []
    for i, item in enumerate(raw):
        line = _item_line(raw, i)
        port = _parse_long_port(item, line) if isinstance(item, CommentedMap) \
            else _parse_short_port(str(item), line)
        if port:
            ports.append(port)
    return ports


def _parse_short_port(spec: str, line: int | None) -> Port | None:
    spec, _, proto = spec.partition("/")
    host_ip = None
    if spec.startswith("["):                       # IPv6: [::1]:8080:80
        host_ip, _, rest = spec[1:].partition("]")
        spec = rest.lstrip(":")
    parts = spec.split(":")
    if host_ip is None and len(parts) == 3:        # 127.0.0.1:8080:80
        host_ip, parts = parts[0], parts[1:]
    if len(parts) == 2:
        published, target = parts
    elif len(parts) == 1:
        published, target = None, parts[0]
    else:
        return None                                 # unrecognised: skip, don't crash
    return Port(host_ip, published, target, proto or "tcp", line)


def _parse_long_port(item: CommentedMap, line: int | None) -> Port | None:
    if "target" not in item:
        return None
    published = item.get("published")
    host_ip = item.get("host_ip")
    return Port(
        host_ip=str(host_ip) if host_ip else None,
        published=str(published) if published is not None else None,
        target=str(item["target"]),
        protocol=str(item.get("protocol", "tcp")),
        line=line,
    )


# ---------- environment ----------

def _to_str(value: Any) -> str | None:
    if value is None:
        return None                                 # passthrough from host env
    if isinstance(value, bool):
        return "true" if value else "false"         # YAML bool -> what Compose sees
    return str(value)


def _parse_env(raw: Any, path: Path) -> dict[str, Located]:
    env: dict[str, Located] = {}
    if isinstance(raw, CommentedMap):               # KEY: value
        for key, value in raw.items():
            env[str(key)] = Located(_to_str(value), path, _key_line(raw, key))
    elif isinstance(raw, CommentedSeq):             # - KEY=value  or  - KEY
        for i, item in enumerate(raw):
            name, sep, value = str(item).partition("=")
            env[name] = Located(value if sep else None, path, _item_line(raw, i))
    return env


# ---------- depends_on / healthcheck ----------

def _parse_depends_on(raw: Any) -> dict[str, str | None]:
    if isinstance(raw, CommentedSeq):               # list form has no conditions
        return {str(n): None for n in raw}
    if isinstance(raw, CommentedMap):
        return {
            str(n): str(v["condition"]) if isinstance(v, CommentedMap) and v.get("condition") else None
            for n, v in raw.items()
        }
    return {}


def _has_healthcheck(raw: Any) -> bool:
    if not isinstance(raw, CommentedMap) or raw.get("disable") is True:
        return False
    test = raw.get("test")
    return bool(test) and list(test)[:1] != ["NONE"] if isinstance(test, CommentedSeq) else bool(test)


# ---------- helpers ----------

def split_image(ref: str) -> tuple[str, str | None]:
    """'localhost:5000/app:1.2' -> ('localhost:5000/app', '1.2'); no tag -> None."""
    if "@" in ref:                                  # digest-pinned counts as pinned
        return ref.split("@", 1)[0], "@digest"
    last = ref.rsplit("/", 1)[-1]                   # colon only counts in the last segment
    if ":" in last:
        name, tag = last.split(":", 1)
        return ref[: len(ref) - len(last)] + name, tag
    return ref, None


def _key_line(node: Any, key: Any) -> int | None:
    try:
        return node.lc.key(key)[0] + 1              # ruamel lines are 0-based
    except (AttributeError, KeyError):
        return None


def _item_line(seq: Any, index: int) -> int | None:
    try:
        return seq.lc.item(index)[0] + 1
    except (AttributeError, IndexError):
        return None