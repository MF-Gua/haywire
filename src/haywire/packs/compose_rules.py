from haywire.models import Finding, Project, Severity
from haywire.packs.base import Pack
from haywire.parsers.compose import split_image
from haywire.credentials import classify_value, is_weak, looks_like_secret_name


PACK = Pack("compose", detect=lambda p: p.compose is not None)

DB_HINTS = ("postgres", "mysql", "mariadb", "mongo", "redis")

def is_database(svc) -> bool:
    return svc.image is not None and any(h in (svc.image.value or "") for h in DB_HINTS)


@PACK.rule("HW301", "Database port published to all interfaces")
def db_port_published(project: Project) -> list[Finding]:
    compose = project.compose
    if compose is None:
        return []
    findings = []
    for svc in compose.services.values():
        if not is_database(svc):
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
        name, tag = split_image(svc.image.value)
        if tag is None or tag == "latest":
            findings.append(Finding(
                rule_id="HW501",
                severity=Severity.WARN,
                message=f"Service '{svc.name}' uses '{svc.image.value}' without a pinned version",
                file=compose.path,
                line=svc.image.line,
                fix=f"Pin a specific version, e.g. '{name}:<version>'",
            ))
    return findings

def is_database(svc) -> bool:
    return svc.image is not None and any(h in (svc.image.value or "") for h in DB_HINTS)


@PACK.rule("HW102", "Credential hardcoded in Compose environment")
def hardcoded_compose_secret(project: Project) -> list[Finding]:
    compose = project.compose
    if compose is None:
        return []
    findings = []
    for svc in compose.services.values():
        for name, located in svc.environment.items():
            if located.value is None or not looks_like_secret_name(name):
                continue                                  # no value = passthrough from the host
            kind, baked_in = classify_value(located.value)
            if kind == "reference":
                continue
            weak = baked_in is not None and is_weak(baked_in)
            findings.append(Finding(
                rule_id="HW102",
                severity=Severity.ERROR if weak else Severity.WARN,
                message=(f"{name} in '{svc.name}' "
                         + ("has a hardcoded default" if kind == "default" else "is a hardcoded literal")
                         + (" and the value is a well-known weak password" if weak else "")),
                file=compose.path,
                line=located.line,
                fix=f"Use ${{{name}}} and set the value in an untracked .env file (or use Docker secrets)",
            ))
    return findings


@PACK.rule("HW302", "Service starts before its database is healthy")
def depends_on_without_health(project: Project) -> list[Finding]:
    compose = project.compose
    if compose is None:
        return []
    findings = []
    reported_no_healthcheck: set[str] = set()
    for svc in compose.services.values():
        for dep_name, condition in svc.depends_on.items():
            dep = compose.services.get(dep_name)
            if dep is None or not is_database(dep):
                continue
            if condition != "service_healthy":
                findings.append(Finding(
                    "HW302", Severity.WARN,
                    f"'{svc.name}' depends on '{dep_name}' but does not wait for it to be healthy",
                    compose.path, svc.line,
                    f"Use depends_on: {{{dep_name}: {{condition: service_healthy}}}}",
                ))
            if not dep.has_healthcheck and dep_name not in reported_no_healthcheck:
                reported_no_healthcheck.add(dep_name)
                findings.append(Finding(
                    "HW302",
                    Severity.ERROR if condition == "service_healthy" else Severity.WARN,
                    f"Database service '{dep_name}' has no healthcheck",
                    compose.path, dep.line,
                    "Add e.g. healthcheck: {test: [\"CMD-SHELL\", \"pg_isready -U $$POSTGRES_USER\"], "
                    "interval: 5s, retries: 10}",
                ))
    return findings