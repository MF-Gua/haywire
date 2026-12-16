import re

SECRET_NAME_HINTS = ("PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY")

WEAK_VALUES = frozenset({
    "", "password", "postgres", "root", "admin", "1234", "12345", "123456",
    "changeme", "secret", "test", "pass", "mysql",
})

# $VAR, ${VAR}, ${VAR:?error}: a pure reference, no value baked in
_REFERENCE = re.compile(r"^\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*(?::?\?[^}]*)?\})$")
# ${VAR:-default} / ${VAR-default}: a reference WITH a baked-in fallback
_WITH_DEFAULT = re.compile(r"^\$\{[A-Za-z_]\w*:?-(?P<default>[^}]*)\}$")

_SPRING_REFERENCE = re.compile(r"^\$\{[^:}]+\}$")
_SPRING_DEFAULT = re.compile(r"^\$\{[^:}]+:(?P<default>[^}]*)\}$")


def classify_spring_value(value: str) -> tuple[str, str | None]:
    if _SPRING_REFERENCE.match(value):
        return "reference", None
    if m := _SPRING_DEFAULT.match(value):
        return "default", m.group("default")
    return "literal", value


def looks_like_secret_name(name: str) -> bool:
    upper = name.upper()
    if upper.endswith("_FILE"):          # POSTGRES_PASSWORD_FILE points at a Docker secret, which is the good pattern
        return False
    return any(hint in upper for hint in SECRET_NAME_HINTS)


def classify_value(value: str) -> tuple[str, str | None]:
    """Return ('reference'|'default'|'literal', the concrete value that is baked in, if any)."""
    if _REFERENCE.match(value):
        return "reference", None
    if m := _WITH_DEFAULT.match(value):
        return "default", m.group("default")
    return "literal", value


def is_weak(value: str) -> bool:
    return value.strip().lower() in WEAK_VALUES