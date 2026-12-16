import json
from collections import Counter
from pathlib import Path

from haywire.models import Finding


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def summary(findings: list[Finding]) -> dict[str, int]:
    counts = Counter(f.severity.name.lower() for f in findings)
    return {k: counts[k] for k in ("error", "warn", "info")}


def as_text(findings: list[Finding], root: Path) -> str:
    if not findings:
        return "No problems found."
    lines = []
    for f in findings:
        loc = _rel(f.file, root) + (f":{f.line}" if f.line else "")
        lines.append(f"{loc}  {f.severity.name:<5}  {f.rule_id}  {f.message}")
        lines.append(f"    fix: {f.fix}")
    s = summary(findings)
    lines += ["", f"{len(findings)} finding(s): {s['error']} error, {s['warn']} warn, {s['info']} info"]
    return "\n".join(lines)


def as_json(findings: list[Finding], root: Path) -> str:
    return json.dumps({
        "findings": [{
            "rule": f.rule_id, "severity": f.severity.name.lower(), "message": f.message,
            "file": _rel(f.file, root), "line": f.line, "fix": f.fix,
        } for f in findings],
        "summary": summary(findings),
    }, indent=2)