import json

import pytest
from typer.testing import CliRunner

from haywire.cli import app
from haywire.credentials import classify_value
from haywire.models import Project
from haywire.packs.compose_rules import (
    db_port_published,
    depends_on_without_health,
    hardcoded_compose_secret,
    unpinned_image,
)
from haywire.parsers.compose import parse_compose

runner = CliRunner()


def project_from(tmp_path, text: str) -> Project:
    f = tmp_path / "docker-compose.yml"
    f.write_text(text)
    return Project(root=tmp_path, compose=parse_compose(f))


# ---- HW301 / HW501 ----

def test_public_db_port_flagged(tmp_path):
    p = project_from(tmp_path, 'services:\n  db:\n    image: postgres:16\n    ports:\n      - "5432:5432"\n')
    [finding] = db_port_published(p)
    assert finding.line == 5 and finding.rule_id == "HW301"


def test_loopback_db_port_ok(tmp_path):
    p = project_from(tmp_path, 'services:\n  db:\n    image: postgres:16\n    ports:\n      - "127.0.0.1:5432:5432"\n')
    assert db_port_published(p) == []


def test_non_db_published_port_ok(tmp_path):
    p = project_from(tmp_path, 'services:\n  web:\n    image: nginx:1.27\n    ports:\n      - "80:80"\n')
    assert db_port_published(p) == []


def test_unpinned_images(tmp_path):
    p = project_from(tmp_path, "services:\n  a:\n    image: nginx\n  b:\n    image: redis:latest\n"
                                "  c:\n    image: postgres:16\n  d:\n    image: ${APP_IMAGE}\n")
    assert [f.line for f in unpinned_image(p)] == [3, 5]


# ---- HW102 ----

@pytest.mark.parametrize("value,expected", [
    ("${DB_PASSWORD}",           ("reference", None)),
    ("$DB_PASSWORD",             ("reference", None)),
    ("${DB_PASSWORD:?must set}", ("reference", None)),
    ("${DB_PASSWORD:-changeme}", ("default", "changeme")),
    ("${DB_PASSWORD-}",          ("default", "")),
    ("hunter2",                  ("literal", "hunter2")),
])
def test_classify_value(value, expected):
    assert classify_value(value) == expected


def test_hardcoded_secret_variants(tmp_path):
    p = project_from(tmp_path, """\
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD: postgres
      POSTGRES_USER: app
      POSTGRES_DB_PASSWORD_FILE: /run/secrets/pw
  app:
    image: myapp:1
    environment:
      - API_TOKEN=${API_TOKEN}
      - JWT_SECRET=${JWT_SECRET:-dev-secret-123}
      - SESSION_SECRET
""")
    findings = hardcoded_compose_secret(p)
    by_line = {f.line: f.severity.name for f in findings}
    assert by_line == {5: "ERROR", 12: "WARN"}


def test_secret_value_never_in_message(tmp_path):
    p = project_from(tmp_path, "services:\n  db:\n    image: postgres:16\n    environment:\n      POSTGRES_PASSWORD: s3cr3t-xyz\n")
    assert all("s3cr3t-xyz" not in f.message + f.fix for f in hardcoded_compose_secret(p))


# ---- HW302 ----

DB_BASE = "services:\n  db:\n    image: postgres:16\n{db_extra}  app:\n    image: myapp:1\n    depends_on:\n{deps}"


def test_depends_on_list_form_flagged(tmp_path):
    p = project_from(tmp_path, DB_BASE.format(db_extra="", deps="      - db\n"))
    assert len(depends_on_without_health(p)) == 2        # no wait condition + no healthcheck


def test_depends_on_healthy_with_healthcheck_ok(tmp_path):
    p = project_from(tmp_path, DB_BASE.format(
        db_extra='    healthcheck:\n      test: ["CMD-SHELL", "pg_isready"]\n',
        deps="      db:\n        condition: service_healthy\n"))
    assert depends_on_without_health(p) == []


def test_service_healthy_without_healthcheck_is_error(tmp_path):
    p = project_from(tmp_path, DB_BASE.format(db_extra="", deps="      db:\n        condition: service_healthy\n"))
    [f] = depends_on_without_health(p)
    assert f.severity.name == "ERROR"


# ---- end to end through the CLI ----

BAD = 'services:\n  db:\n    image: postgres\n    ports:\n      - "5432:5432"\n'
GOOD = "services:\n  db:\n    image: postgres:16\n"


def test_cli_findings_exit_1_and_json(tmp_path):
    (tmp_path / "docker-compose.yml").write_text(BAD)
    result = runner.invoke(app, ["check", str(tmp_path), "--format", "json"])
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert {f["rule"] for f in data["findings"]} == {"HW301", "HW501"}


def test_cli_clean_project_exit_0(tmp_path):
    (tmp_path / "docker-compose.yml").write_text(GOOD)
    assert runner.invoke(app, ["check", str(tmp_path)]).exit_code == 0


def test_cli_empty_dir_exit_2(tmp_path):
    assert runner.invoke(app, ["check", str(tmp_path)]).exit_code == 2


def test_cli_broken_yaml_reports_not_crashes(tmp_path):
    (tmp_path / "docker-compose.yml").write_text("services: [unclosed")
    result = runner.invoke(app, ["check", str(tmp_path)])
    assert result.exit_code == 1 and "HW000" in result.stdout


def test_cli_disable_rule(tmp_path):
    (tmp_path / "docker-compose.yml").write_text(BAD)
    result = runner.invoke(app, ["check", str(tmp_path), "--disable", "HW301", "--disable", "HW501"])
    assert result.exit_code == 0