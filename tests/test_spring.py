import pytest

from haywire.models import Project
from haywire.packs.spring_rules import destructive_ddl_auto, hardcoded_spring_secret
from haywire.parsers.spring import SpringConfig, canonical, find_config_files, parse_spring_file


@pytest.mark.parametrize("key", ["spring.jpa.hibernate.ddlAuto", "spring.jpa.hibernate.ddl_auto"])
def test_canonical_relaxed_binding(key):
    assert canonical(key) == canonical("spring.jpa.hibernate.ddl-auto")


def test_properties_parsing(tmp_path):
    f = tmp_path / "application.properties"
    f.write_text(
        "# comment\n"
        "server.port=8080\n"
        "spring.datasource.url = jdbc:postgresql://db:5432/app\n"
        "spring.jpa.hibernate.ddl-auto: update\n"
        "long.value=a\\\n"
        "  b\n"
        "flag\n"
    )
    props = {p.key: p for p in parse_spring_file(f)}
    assert props["server.port"].value == "8080" and props["server.port"].line == 2
    assert props["spring.datasource.url"].value == "jdbc:postgresql://db:5432/app"
    assert props["spring.jpa.hibernate.ddl-auto"].value == "update"
    assert props["long.value"].value == "ab"
    assert props["flag"].value == ""


def test_yaml_flatten_with_lines(tmp_path):
    f = tmp_path / "application.yml"
    f.write_text(
        "spring:\n"
        "  datasource:\n"
        "    password: secret\n"
        "  jpa:\n"
        "    hibernate:\n"
        "      ddl-auto: update\n"
        "management:\n"
        "  endpoints:\n"
        "    web:\n"
        "      exposure:\n"
        "        include: [health, info]\n"
    )
    props = {p.key: p for p in parse_spring_file(f)}
    assert props["spring.datasource.password"].line == 3
    assert props["spring.jpa.hibernate.ddl-auto"].value == "update"
    assert props["management.endpoints.web.exposure.include[0]"].value == "health"
    assert props["management.endpoints.web.exposure.include[1]"].line == 11


def test_profile_from_filename(tmp_path):
    prod = tmp_path / "application-prod.yml"
    prod.write_text("a: b\n")
    base = tmp_path / "application.yml"
    base.write_text("a: b\n")
    assert parse_spring_file(prod)[0].profile == "prod"
    assert parse_spring_file(base)[0].profile is None


def test_multi_document_profiles(tmp_path):
    f = tmp_path / "application.yml"
    f.write_text("a: 1\n---\nspring:\n  config:\n    activate:\n      on-profile: prod\nb: 2\n")
    props = {p.key: p for p in parse_spring_file(f)}
    assert props["a"].profile is None
    assert props["b"].profile == "prod"


def test_discovery_ignores_test_and_build_dirs(tmp_path):
    for rel in ["src/main/resources/application.yml", "src/test/resources/application.yml",
                "target/classes/application.yml", "config/application-prod.properties",
                "docs/application.yml"]:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("a: b\n")
    found = {p.relative_to(tmp_path).as_posix() for p in find_config_files(tmp_path)}
    assert found == {"src/main/resources/application.yml", "config/application-prod.properties"}


# ---- rules ----

def spring_project(tmp_path, name: str, text: str) -> Project:
    f = tmp_path / name
    f.write_text(text)
    return Project(root=tmp_path, spring=SpringConfig(files=[f], properties=parse_spring_file(f)))


def test_hw101_variants(tmp_path):
    p = spring_project(tmp_path, "application.properties",
        "spring.datasource.password=postgres\n"
        "jwt.secret=${JWT_SECRET}\n"
        "app.api-key=${API_KEY:fallback-123}\n"
        "jwt.token-expiration=86400000\n"
        "spring.datasource.username=app\n")
    assert {f.line: f.severity.name for f in hardcoded_spring_secret(p)} == {1: "ERROR", 3: "WARN"}


def test_hw101_skips_dev_profile(tmp_path):
    p = spring_project(tmp_path, "application-dev.properties", "spring.datasource.password=postgres\n")
    assert hardcoded_spring_secret(p) == []


def test_hw101_never_prints_secret(tmp_path):
    p = spring_project(tmp_path, "application.properties", "jwt.secret=s3cr3t-xyz\n")
    assert all("s3cr3t-xyz" not in f.message + f.fix for f in hardcoded_spring_secret(p))


@pytest.mark.parametrize("value,expected", [
    ("create", "ERROR"), ("create-drop", "ERROR"), ("update", "WARN"), ("validate", None), ("none", None),
])
def test_hw201(tmp_path, value, expected):
    p = spring_project(tmp_path, "application.properties", f"spring.jpa.hibernate.ddlAuto={value}\n")
    assert [f.severity.name for f in destructive_ddl_auto(p)] == ([expected] if expected else [])


def test_hw201_skips_test_profile(tmp_path):
    p = spring_project(tmp_path, "application-test.properties", "spring.jpa.hibernate.ddl-auto=create-drop\n")
    assert destructive_ddl_auto(p) == []