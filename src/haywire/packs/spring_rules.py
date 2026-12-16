import re

from haywire.packs.compose_rules import is_database
from haywire.parsers.spring import canonical

from haywire.credentials import classify_spring_value, is_weak
from haywire.models import Finding, Project, Severity
from haywire.packs.base import Pack

PACK = Pack("spring", detect=lambda p: p.spring is not None and bool(p.spring.properties))

NON_PROD_PROFILES = {"dev", "test", "local"}
SECRET_SUFFIXES = ("PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY", "SECRET_KEY", "PRIVATE_KEY")


def is_non_prod(profile: str | None) -> bool:
    return profile is not None and profile.lower() in NON_PROD_PROFILES


def is_secret_key(key: str) -> bool:
    # suffix, not substring: 'jwt.token-expiration' is a number, not a secret
    last = key.rsplit(".", 1)[-1].upper().replace("-", "_")
    return last.endswith(SECRET_SUFFIXES)


def _env_name(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", key).strip("_").upper()


@PACK.rule("HW101", "Credential hardcoded in Spring configuration")
def hardcoded_spring_secret(project: Project) -> list[Finding]:
    spring = project.spring
    if spring is None:
        return []
    findings = []
    for prop in spring.properties:
        if is_non_prod(prop.profile) or not is_secret_key(prop.key):
            continue
        kind, baked_in = classify_spring_value(prop.value)
        if kind == "reference":
            continue
        weak = baked_in is not None and is_weak(baked_in)
        where = f" (profile '{prop.profile}')" if prop.profile else ""
        findings.append(Finding(
            rule_id="HW101",
            severity=Severity.ERROR if weak else Severity.WARN,
            message=f"{prop.key}{where} "
                    + ("has a hardcoded default" if kind == "default" else "is a hardcoded literal")
                    + (" and the value is a well-known weak password" if weak else ""),
            file=prop.file,
            line=prop.line,
            fix=f"Use ${{{_env_name(prop.key)}}} and provide the value through the environment or an untracked .env file",
        ))
    return findings


@PACK.rule("HW201", "Hibernate may change or drop the schema at startup")
def destructive_ddl_auto(project: Project) -> list[Finding]:
    spring = project.spring
    if spring is None:
        return []
    findings = []
    for prop in spring.find("spring.jpa.hibernate.ddl-auto"):
        if is_non_prod(prop.profile):
            continue
        value = prop.value.strip().lower()
        if value in ("create", "create-drop"):
            severity = Severity.ERROR
        elif value == "update":
            severity = Severity.WARN
        else:
            continue
        where = f" (profile '{prop.profile}')" if prop.profile else ""
        findings.append(Finding(
            "HW201", severity,
            f"spring.jpa.hibernate.ddl-auto is '{value}'{where}",
            prop.file, prop.line,
            "Use 'validate' or 'none' and manage the schema with Flyway or Liquibase migrations",
        ))
    return findings

SENSITIVE_ENDPOINTS = {"env", "heapdump", "threaddump", "configprops", "shutdown"}
_LIST_INDEX = re.compile(r"\[\d+\]$")


def _app_publishes_port(project: Project) -> bool | None:
    """True/False if Compose shows whether the app is reachable from outside, None if unknown."""
    if project.compose is None:
        return None
    services = list(project.compose.services.values())
    apps = [s for s in services if s.has_build] or [s for s in services if not is_database(s)]
    return any(port.is_public for s in apps for port in s.ports)


@PACK.rule("HW202", "Actuator endpoints exposed over HTTP")
def exposed_actuator(project: Project) -> list[Finding]:
    spring = project.spring
    if spring is None:
        return []
    wanted = canonical("management.endpoints.web.exposure.include")
    published = _app_publishes_port(project)
    findings = []
    for prop in spring.properties:
        # handles both 'include: a,b' and the YAML list form 'include[0]', 'include[1]'
        if canonical(_LIST_INDEX.sub("", prop.key)) != wanted or is_non_prod(prop.profile):
            continue
        names = {n.strip().lower() for n in prop.value.split(",") if n.strip()}
        risky = sorted(names & SENSITIVE_ENDPOINTS)
        if "*" not in names and not risky:
            continue
        what = "all actuator endpoints" if "*" in names else f"sensitive actuator endpoints ({', '.join(risky)})"
        if published is True:
            suffix, severity = " and the app publishes a port to all interfaces", Severity.ERROR
        elif published is None:
            suffix, severity = " (no Compose file, so it is unknown whether the port is reachable)", Severity.WARN
        else:
            suffix, severity = "", Severity.WARN
        findings.append(Finding(
            "HW202", severity, f"{prop.key} exposes {what}{suffix}",
            prop.file, prop.line,
            "Expose only health (and info if needed), or move management to a separate internal port "
            "with management.server.port",
        ))
    return findings