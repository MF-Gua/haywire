from haywire.models import Project, Rule
from haywire.packs import compose_rules
from haywire.packs import spring_rules


ALL_PACKS = [compose_rules.PACK, spring_rules.PACK]

def active_rules(project: Project) -> list[Rule]:
    return [r for p in ALL_PACKS if p.detect(project) for r in p.rules]