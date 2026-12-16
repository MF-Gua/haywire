import pytest
from haywire.models import ParseError
from haywire.parsers.compose import parse_compose, split_image, _parse_short_port


@pytest.mark.parametrize("spec,host_ip,published,target,public", [
    ("80",                  None,        None,   "80",   True),
    ("8080:80",             None,        "8080", "80",   True),
    ("127.0.0.1:5432:5432", "127.0.0.1", "5432", "5432", False),
    ("0.0.0.0:80:80",       "0.0.0.0",   "80",   "80",   True),
    ("[::1]:8080:80",       "::1",       "8080", "80",   False),
    ("5353:53/udp",         None,        "5353", "53",   True),
])
def test_short_ports(spec, host_ip, published, target, public):
    p = _parse_short_port(spec, 1)
    assert (p.host_ip, p.published, p.target, p.is_public) == (host_ip, published, target, public)


@pytest.mark.parametrize("ref,expected", [
    ("postgres",                 ("postgres", None)),
    ("postgres:16",              ("postgres", "16")),
    ("postgres:latest",          ("postgres", "latest")),
    ("localhost:5000/app",       ("localhost:5000/app", None)),
    ("localhost:5000/app:1.2",   ("localhost:5000/app", "1.2")),
    ("nginx@sha256:abc",         ("nginx", "@digest")),
])
def test_split_image(ref, expected):
    assert split_image(ref) == expected


def test_full_file(tmp_path):
    f = tmp_path / "docker-compose.yml"
    f.write_text("""\
services:
  db:
    image: postgres:16
    ports:
      - "5432:5432"
    environment:
      POSTGRES_PASSWORD: postgres
  app:
    build: .
    ports:
      - target: 8080
        published: 8080
        host_ip: 127.0.0.1
    environment:
      - SPRING_DATASOURCE_PASSWORD=postgres
      - DEBUG
    depends_on:
      - db
""")
    cf = parse_compose(f)
    db, app = cf.services["db"], cf.services["app"]
    assert db.ports[0].is_public and db.ports[0].line == 5
    assert db.environment["POSTGRES_PASSWORD"].value == "postgres"
    assert not app.ports[0].is_public
    assert app.environment["DEBUG"].value is None
    assert app.depends_on == {"db": None}


@pytest.mark.parametrize("content", ["", "just: a mapping", "services: [unclosed", "services:\n  - not a map"])
def test_bad_files_raise_parse_error(tmp_path, content):
    f = tmp_path / "docker-compose.yml"
    f.write_text(content)
    with pytest.raises(ParseError):
        parse_compose(f)


def test_missing_file(tmp_path):
    with pytest.raises(ParseError):
        parse_compose(tmp_path / "nope.yml")