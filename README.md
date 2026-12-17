# haywire

Et kommandolinjeværktøj, der tjekker et Docker Compose / Spring Boot-projekt for almindelige fejl, der gør det uegnet til produktion, og tjekker det **på tværs af filer**.

Eksisterende værktøjer kigger på én fil ad gangen. En Compose-fil og en Spring-konfiguration kan hver for sig se fine ud og alligevel være farlige sammen: den samme adgangskode hardcodet begge steder, en databaseport udstillet til netværket, eller actuator-endpoints eksponeret på en port, som Compose publicerer. haywire læser `docker-compose.yml`, `application.properties`/`.yml` og `.env` samlet og rapporterer hvert problem med fil, linjenummer og et forslag til rettelse.

Det kræver ingen konfiguration, kører på langt under et sekund og returnerer en exit code, så det kan bruges i CI.

> Værktøjets egne beskeder (findings og fixes) er på engelsk. Dokumentationen her er på dansk.

## Eksempel

```
$ haywire check ~/projects/seismic-monitor
compose.yml:3  WARN   HW501  Service 'sensors' uses 'ghcr.io/example/simulator:latest' without a pinned version
    fix: Pin a specific version, e.g. 'ghcr.io/example/simulator:<version>'
src/main/resources/application.properties:5  WARN   HW101  spring.datasource.password is a hardcoded literal
    fix: Use ${SPRING_DATASOURCE_PASSWORD} and provide the value through the environment or an untracked .env file
src/main/resources/application.properties:8  WARN   HW201  spring.jpa.hibernate.ddl-auto is 'update'
    fix: Use 'validate' or 'none' and manage the schema with Flyway or Liquibase migrations

3 finding(s): 0 error, 3 warn, 0 info
```

Hemmelige værdier bliver aldrig skrevet ud i fundene. Rapporter havner i terminaler, CI-logs og JSON-filer, og et sikkerhedsværktøj må ikke kopiere adgangskoder ind i dem.

## Kom i gang

### Forudsætninger

| Værktøj                                       | Påkrævet                              |

| Python 3.14 eller nyere                       | Ja (medmindre du kun bruger Docker) |

| [uv](https://docs.astral.sh/uv/) eller `pipx` | Ja (medmindre du kun bruger Docker) |

| git                                           | Anbefalet. Uden git springes tracked-tjekket over, og `.gitignore` tjekkes stadig |

| Docker                                        | Nej, kun hvis du vil køre værktøjet som container |

Installér uv, hvis du ikke har det:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Installation

```bash
git clone https://github.com/MF-Gua/haywire
cd haywire
```

Vælg én af tre måder at køre det på:

**A. Installér som kommando (anbefalet)**

```bash
uv tool install .        # eller: pipx install .
haywire check --help
```

**B. Kør direkte fra klonen uden at installere**

```bash
uv sync
uv run haywire check <sti-til-projekt>
```

**C. Kør i Docker** (se afsnittet [Docker](#docker))

### Første kørsel

```bash
haywire check ~/path/to/<mit-spring-boot-projekt>
```

Peg på mappen, der indeholder projektets rod (dér hvor `docker-compose.yml` og `.env` ligger). Uden sti scannes den aktuelle mappe.

## Brug

```bash
haywire check [STI] [--format text|json] [--min-severity info|warn|error] [--disable REGEL ...]
```

| Option | Betydning |
|---|---|
| `STI` | Projektmappe, der skal scannes (standard: den aktuelle mappe) |
| `--format json` | Maskinlæsbart output med en `findings`-liste og en `summary` |
| `--min-severity` | Skjul fund under dette niveau |
| `--disable HW301` | Spring en regel over (kan gentages flere gange) |

Eksempler:

```bash
haywire check .                                   # almindeligt output
haywire check . --format json                     # til scripts og værktøjer
haywire check . --min-severity error              # kun alvorlige fund
haywire check . --disable HW501 --disable HW301   # spring to regler over
```

### Exit codes

| Exit Code | Betydning |

| 0         | Ingen fund (efter `--min-severity` og `--disable` er anvendt) |
| 1         | Ét eller flere fund |
| 2         | Intet at analysere (ingen Compose-, Spring- eller `.env`-filer fundet) |

Det gør det muligt at bruge værktøjet som en port i CI eller som pre-commit hook. Hvis du kun vil fejle på alvorlige problemer, så brug `--min-severity error`:

```bash
haywire check . --min-severity error || exit 1
```

### Docker

Byg imaget og scan et projekt ved at mounte det read-only:

```bash
docker build -t haywire .
docker run --rm -v "$PWD":/project:ro haywire
docker run --rm -v "$PWD":/project:ro haywire check . --format json --min-severity warn
```

Containeren kører som ikke-root-bruger, projektet mountes read-only, og containerens exit code er haywires exit code.

| Problem | Løsning |

| `permission denied` ved mount på Fedora/Nobara/RHEL (SELinux) | Tilføj `z`: `-v "$PWD":/project:ro,z`. Brug kun dette på selve projektmappen, ikke på en overmappe som hjemmemappen |
| Filer, som kun din bruger kan læse (fx `.env` med mode 600) | Kør som din egen bruger: `docker run --rm --user "$(id -u):$(id -g)" -v "$PWD":/project:ro haywire` |

## Regler

| ID    | Alvorlighed    | Hvad den finder |

| HW000 | error          | En fil kunne ikke parses (ødelagt YAML, ulæselig fil). Rapporteres i stedet for at programmet crasher. |
| HW101 | warn / error   | Credential hardcodet i Spring-konfiguration (nøgler der slutter på `password`, `secret`, `token`, `api-key` m.fl.). Error ved velkendte svage værdier, også som fallback i `${PW:postgres}`. Dev-, test- og local-profiler springes over. |
| HW102 | warn / error   | Credential hardcodet i en Compose `environment:`-linje, inkl. `${VAR:-default}`-fælden, hvor en fallback stille og roligt ender i produktion. `*_FILE`-variabler (Docker secrets) accepteres. |
| HW103 | error          | **Den samme** hardcodede credential optræder både i Compose og i Spring-konfigurationen. |
| HW201 | warn / error   | `spring.jpa.hibernate.ddl-auto` er `update` (warn) eller `create` / `create-drop` (error) uden for dev/test-profiler. |
| HW202 | warn / error   | Actuator-endpoints eksponeret over HTTP (`*`, eller `env`, `heapdump`, `threaddump`, `configprops`, `shutdown`). Error, når Compose viser, at appen publicerer en port på alle interfaces. |
| HW301 | warn           | En databasetjeneste (postgres, mysql, mariadb, mongo, redis) publicerer en port på alle interfaces. Porte bundet til `127.0.0.1` / `::1` er i orden. |
| HW302 | warn / error   | En tjeneste afhænger af en database uden `condition: service_healthy`, eller databasen har ingen healthcheck. |
| HW401 | warn / error   | En `.env`-fil er ikke dækket af `.gitignore` (warn), eller er **tracked af git** (error, fordi en senere ignore ikke fjerner filen fra historikken). |
| HW501 | warn           | Compose-image uden fastlåst version (ingen tag eller `:latest`). |
| HW999 | error          | En regel crashede (en fejl i haywire). De øvrige regler kører videre. |

Spring-property-navne følger Springs relaxed binding, så `ddl-auto`, `ddlAuto` og `ddl_auto` behandles som samme nøgle. Både `.properties` og `.yml` understøttes, inkl. YAML-filer med flere dokumenter og profilfiler som `application-prod.yml`.

## Begrænsninger

haywire læser det, der står **committet i filerne**, ikke det der kører i produktion, så værktøjet kan tage fejl i begge retninger.

- En værdi i `application.properties` kan blive overskrevet af en profil eller en miljøvariabel ved kørsel. haywire evaluerer ikke dette.
- Kun healthchecks defineret i Compose ses, ikke dem der er bagt ind i et image.
- "App-tjenesten" er et gæt (en tjeneste med `build:`, ellers enhver ikke-database), og databaser genkendes på image-navnet. En reverse proxy foran appen eller et usædvanligt database-image kan give forkerte resultater.
- Spring Security-regler for `/actuator/**` og en separat `management.server.port` indgår ikke i HW202.
- Kun Compose-filen og `.env`-filer i projektets rod læses. `docker-compose.override.yml`, `env_file:`-referencer og Compose `extends` bliver ikke flettet ind. Kun `.gitignore` i roden læses.
- `${VAR}`-image-referencer kan ikke vurderes statisk og springes over.
- Spring-konfiguration findes kun i `src/main/resources`, `config/` og projektets rod. Test-ressourcer ignoreres med vilje.
- Værktøjet eksekverer intet: ingen netværksadgang, ingen Docker daemon, ingen Java.

## Udvikling

```bash
git clone <repository-url>
cd haywire
uv sync
uv run pytest
```

Alle tests skal bestå, før du committer. Testene bruger midlertidige mapper (`tmp_path`), så de rører ikke dine egne filer. To tests springes over, hvis git ikke er installeret.

Struktur:

```
src/haywire/
├── cli.py            # Typer-CLI
├── engine.py         # kører reglerne og isolerer crashes
├── loader.py         # finder og parser filer til et Project; parsefejl bliver til fund
├── models.py         # Finding, Severity, Project, Rule
├── report.py         # tekst- og JSON-output
├── credentials.py    # genkendelse af hemmelige navne og placeholders
├── parsers/          # compose, spring (.properties + YAML), gitinfo
└── packs/            # regler grupperet efter hvad de kræver: compose, spring, cross-file, env
```

En regel er en almindelig funktion fra et `Project` til en liste af `Finding`s, registreret med en decorator på sin pack:

```python
@PACK.rule("HW301", "Database port published to all interfaces")
def db_port_published(project: Project) -> list[Finding]:
    ...
```

En pack kører kun, hvis dens input findes (`detect`), så et projekt uden Compose-fil springer simpelthen Compose- og cross-file-reglerne over. Al parsing og normalisering (tre port-syntakser, liste- og map-environment, `depends_on`-former, relaxed binding) sker i parserne, så reglerne får rene data og er nemme at teste.

## Videreudvikling

Følgende er **ikke implementeret**. Det beskriver, hvordan arkitekturen er tænkt til at skalere applikationen.

### Tilføje Flask

Det kræver kun tre ting, og eksisterende kode skal ikke ændres bortset fra én linje:

1. **Parser:** `parsers/python_src.py` finder `.py`-filer (springer `.venv`, `tests` og `__pycache__` over) og parser dem med standardbibliotekets `ast`-modul. `SyntaxError` håndteres som `ParseError`, ligesom ved YAML. Resultatet gemmes i et nyt felt på `Project`, fx `python_sources`.
2. **Pack:** `packs/flask_rules.py` med `PACK = Pack("flask", detect=...)`, hvor `detect` er sand, hvis en fil importerer `flask`.
3. **Registrering:** tilføj packen til `ALL_PACKS` i `packs/__init__.py`.

Mulige regler (HW6xx):

| ID | Idé |
|---|---|
| HW601 | `app.run(debug=True)` eller `FLASK_DEBUG=1` / `FLASK_ENV=development` i Compose |
| HW602 | Hardcodet `SECRET_KEY` (`app.secret_key = "..."` eller `app.config["SECRET_KEY"] = "..."`) |
| HW603 | Flasks udviklingsserver (`flask run` / `python app.py`) i Dockerfile `CMD` i stedet for gunicorn eller waitress |

Bemærk: `app.run(debug=True)` under `if __name__ == "__main__":` er normal Flask-praksis og kører aldrig, hvis containeren starter gunicorn. En god HW601 bør derfor kun melde fejl, når Dockerfile eller Compose faktisk starter filen med Python. Det er endnu en cross-file-regel og kræver en lille Dockerfile-parser.

### Tilføje andre sprog og frameworks

Mønstret er altid det samme: **parser → normaliserede data på `Project` → regler i en pack**. Reglerne kender kun de normaliserede typer, aldrig filformatet.

| Stack | Filer der skal parses | Eksempler på regler |
|---|---|---|
| Django | `settings.py` via `ast` | `DEBUG = True`, hardcodet `SECRET_KEY`, `ALLOWED_HOSTS = ["*"]` |
| Node / Express | `package.json`, `.env` | `NODE_ENV` ikke `production`, hardcodede tokens, `start`-script der kører `nodemon` |
| .NET | `appsettings.json` | Hardcodede connection strings, `AllowedHosts: "*"` |
| Dockerfile (alle stakke) | `Dockerfile` | Ingen `USER`, `:latest`-basisimage, hemmeligheder i `ENV` |

De stack-uafhængige Compose-regler (HW301, HW302, HW501 m.fl.) virker allerede for alle sprog. Det er kun de stack-specifikke regler, der skal skrives pr. framework.

Arkitektoniske forbedringer, hvis værktøjet skulle bruges mere bredt:

- **Pack-registrering via entry points** (`importlib.metadata`), så andre kan udgive packs som egne pakker uden at ændre haywire.
- **Konfigurationsfil** (fx `.haywire.toml`) til at slå regler fra og tilpasse alvorlighed pr. projekt i stedet for kun `--disable`.
- **Regel-ID-intervaller pr. pack** (HW1xx Spring, HW3xx Compose, HW6xx Flask osv.), så ID'er forbliver stabile og forståelige.
- **Merge af override-filer** (`docker-compose.override.yml`, `env_file:`), som beskrevet under begrænsninger.

