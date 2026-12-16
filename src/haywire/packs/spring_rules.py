import re

from haywire.credentials import classify_spring_value, is_weak
from haywire.models import Finding, Project, Severity
from haywire.packs.base import Pack

PACK = Pack("spring", detect=lambda p: p.spring is not None and bool(p.spring.properties))

NON_PROD_PROFILES = {"dev", "test", "local"}
SECRET_SUFFIXES = ("PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY", "SECRET_KEY", "PRIVATE_KEY")


def _is_non_prod(profile: str | None) -> bool:
    return profile is not None and profile.lower() in NON_PROD_PROFILES


def _is_secret_key(key: str) -> bool:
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
        if _is_non_prod(prop.profile) or not _is_secret_key(prop.key):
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
        if _is_non_prod(prop.profile):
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