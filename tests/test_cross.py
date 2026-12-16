import pytest

from haywire.models import Project
from haywire.packs.cross_rules import duplicated_credential
from haywire.packs.spring_rules import exposed_actuator
from haywire.parsers.compose import parse_compose
from haywire.parsers.spring import SpringConfig, parse_spring_file

APP_PUBLIC = 'services:\n  app:\n    build: .\n    ports:\n      - "8080:8080"\n'
APP_LOCAL = 'services:\n  app:\n    build: .\n    ports:\n      - "127.0.0.1:8080:8080"\n'
INCLUDE = "management.endpoints.web.exposure.include"


def make(tmp_path, props: str, compose: str | None = None, name: str = "application.properties") -> Project:
    f = tmp_path / name
    f.write_text(props)
    project = Project(root=tmp_path, spring=SpringConfig(files=[f], properties=parse_spring_file(f)))
    if compose is not None:
        c = tmp_path / "docker-compose.yml"
        c.write_text(compose)
        project.compose = parse_compose(c)
    return project


# ---- HW202 ----

@pytest.mark.parametrize("props,compose,expected", [
    (f"{INCLUDE}=*\n",                APP_PUBLIC, "ERROR"),
    (f"{INCLUDE}=*\n",                APP_LOCAL,  "WARN"),
    (f"{INCLUDE}=*\n",                None,       "WARN"),
    (f"{INCLUDE}=health,env\n",       APP_PUBLIC, "ERROR"),
    (f"{INCLUDE} = health , info\n",  APP_PUBLIC, None),
    ("server.port=8080\n",            APP_PUBLIC, None),
])
def test_hw202(tmp_path, props, compose, expected):
    findings = exposed_actuator(make(tmp_path, props, compose))
    assert [f.severity.name for f in findings] == ([expected] if expected else [])


def test_hw202_yaml_list_form(tmp_path):
    p = make(tmp_path, "management:\n  endpoints:\n    web:\n      exposure:\n        include:\n          - '*'\n",
             APP_PUBLIC, name="application.yml")
    [f] = exposed_actuator(p)
    assert f.severity.name == "ERROR" and f.line == 6


def test_hw202_skips_dev_profile(tmp_path):
    p = make(tmp_path, f"{INCLUDE}=*\n", APP_PUBLIC, name="application-dev.properties")
    assert exposed_actuator(p) == []


# ---- HW103 ----

def compose_with(value: str) -> str:
    return f"services:\n  db:\n    image: postgres:16\n    environment:\n      POSTGRES_PASSWORD: {value}\n"


def test_hw103_same_literal_flagged(tmp_path):
    p = make(tmp_path, "spring.datasource.password=hunter2\n", compose_with("hunter2"))
    [f] = duplicated_credential(p)
    assert f.line == 1 and "docker-compose.yml:5" in f.message
    assert "hunter2" not in f.message + f.fix


def test_hw103_defaults_count_too(tmp_path):
    p = make(tmp_path, "spring.datasource.password=${DB_PASSWORD:hunter2}\n", compose_with("${DB_PASSWORD:-hunter2}"))
    assert len(duplicated_credential(p)) == 1


@pytest.mark.parametrize("props,compose_value", [
    ("spring.datasource.password=other\n",     "hunter2"),            # different values
    ("spring.datasource.password=${DB_PW}\n",  "hunter2"),            # Spring side is a reference
    ("spring.datasource.password=hunter2\n",   "${DB_PW}"),           # Compose side is a reference
])
def test_hw103_no_finding(tmp_path, props, compose_value):
    assert duplicated_credential(make(tmp_path, props, compose_with(compose_value))) == []


def test_hw103_needs_both_files(tmp_path):
    assert duplicated_credential(make(tmp_path, "spring.datasource.password=hunter2\n")) == []