from typing import Any


def key_line(node: Any, key: Any) -> int | None:
    try:
        return node.lc.key(key)[0] + 1              # ruamel lines are 0-based
    except (AttributeError, KeyError):
        return None


def item_line(seq: Any, index: int) -> int | None:
    try:
        return seq.lc.item(index)[0] + 1
    except (AttributeError, IndexError):
        return None