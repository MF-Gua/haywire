from haywire.models import Project, Rule
from haywire.packs import compose_rules   # add spring_rules, flask_rules later

ALL_PACKS = [compose_rules.PACK]

def active_rules(project: Project) -> list[Rule]:
    return [r for p in ALL_PACKS if p.detect(project) for r in p.rules]