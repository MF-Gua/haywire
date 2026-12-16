from haywire.models import Finding, Project, Severity
from haywire.packs import active_rules


def run(project: Project, disabled: frozenset[str] = frozenset()) -> list[Finding]:
    findings = list(project.issues)              # parse problems found by the loader
    for rule in active_rules(project):
        if rule.id in disabled:
            continue
        try:
            findings.extend(rule.check(project))
        except Exception as exc:                 # deliberate: one buggy rule must not hide the others
            findings.append(Finding(
                "HW999", Severity.ERROR, f"Rule {rule.id} crashed: {exc!r}",
                project.root, None, "This is a bug in haywire",
            ))
    return sorted(findings, key=lambda f: (str(f.file), f.line or 0, f.rule_id))