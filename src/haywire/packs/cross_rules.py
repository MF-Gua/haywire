from haywire.credentials import (
    classify_spring_value, classify_value, looks_like_secret_name,
)
from haywire.models import Finding, Project, Severity
from haywire.packs.base import Pack
from haywire.packs.spring_rules import is_non_prod, is_secret_key

PACK = Pack(
    "cross-file",
    detect=lambda p: p.compose is not None and p.spring is not None and bool(p.spring.properties),
)


@PACK.rule("HW103", "Same credential hardcoded in Compose and Spring configuration")
def duplicated_credential(project: Project) -> list[Finding]:
    compose, spring = project.compose, project.spring
    if compose is None or spring is None:
        return []

    compose_values: dict[str, tuple[str, int | None]] = {}      # secret value -> (where, line)
    for svc in compose.services.values():
        for name, located in svc.environment.items():
            if located.value is None or not looks_like_secret_name(name):
                continue
            _, baked_in = classify_value(located.value)
            if baked_in:                                          # skips references and empty values
                compose_values.setdefault(baked_in, (f"{svc.name}.{name}", located.line))

    findings = []
    for prop in spring.properties:
        if is_non_prod(prop.profile) or not is_secret_key(prop.key):
            continue
        _, baked_in = classify_spring_value(prop.value)
        if baked_in and baked_in in compose_values:
            where, line = compose_values[baked_in]
            findings.append(Finding(
                "HW103", Severity.ERROR,
                f"{prop.key} has the same hardcoded value as {where} in {compose.path.name}:{line}",
                prop.file, prop.line,
                "Define the secret once in an untracked .env file and reference it from both places",
            ))
    return findings