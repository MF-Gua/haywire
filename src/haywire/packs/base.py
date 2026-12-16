from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable
from haywire.models import Project, Rule

@dataclass
class Pack:
    name: str
    detect: Callable[[Project], bool]
    rules: list[Rule] = field(default_factory=list)

    def rule(self, id: str, title: str):
        def register(fn):
            self.rules.append(Rule(id, title, fn))
            return fn
        return register