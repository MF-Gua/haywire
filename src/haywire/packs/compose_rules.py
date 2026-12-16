from haywire.models import Finding, Project, Severity
from haywire.packs.base import Pack
from haywire.parsers.compose import split_image

PACK = Pack("compose", detect=lambda p: p.compose is not None)

DB_HINTS = ("postgres", "mysql", "mariadb", "mongo", "redis")


@PACK.rule("HW301", "Database port published to all interfaces")
def db_port_published(project: Project) -> list[Finding]:
    compose = project.compose
    if compose is None:
        return []
    findings = []
    for svc in compose.services.values():
        if svc.image is None or not any(h in (svc.image.value or "") for h in DB_HINTS):
            continue
        for port in svc.ports:
            if port.is_public:
                findings.append(Finding(
                    rule_id="HW301",
                    severity=Severity.WARN,
                    message=f"Service '{svc.name}' publishes database port {port.target} on all interfaces",
                    file=compose.path,
                    line=port.line,
                    fix=f'Bind to localhost ("127.0.0.1:{port.published or port.target}:{port.target}") '
                        "or remove the mapping and let other services use the Compose network",
                ))
    return findings


@PACK.rule("HW501", "Image not pinned to a version")
def unpinned_image(project: Project) -> list[Finding]:
    compose = project.compose
    if compose is None:
        return []
    findings = []
    for svc in compose.services.values():
        if svc.image is None or not svc.image.value or "$" in svc.image.value:
            continue                      # ${VAR} images can't be judged statically
        _, tag = split_image(svc.image.value)
        if tag is None or tag == "latest":
            findings.append(Finding(
                rule_id="HW501",
                severity=Severity.WARN,
                message=f"Service '{svc.name}' uses '{svc.image.value}' without a pinned version",
                file=compose.path,
                line=svc.image.line,
                fix="Pin a specific version, e.g. 'postgres:16'",
            ))
    return findings