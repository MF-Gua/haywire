from haywire.models import Project, Rule
from haywire.packs import compose_rules, cross_rules, env_rules, spring_rules

ALL_PACKS = [compose_rules.PACK, spring_rules.PACK, cross_rules.PACK, env_rules.PACK]



def active_rules(project: Project) -> list[Rule]:
    return [r for p in ALL_PACKS if p.detect(project) for r in p.rules]

