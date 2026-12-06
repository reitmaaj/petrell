"""Static initial conditions; all subsequent psychology belongs to brain.pmr."""
from pathlib import Path
import json

from petrell import parse

ROOT = Path(__file__).resolve().parent
ACTORS = ("hero", "mael", "aino")
EMOTIONS = ("anger","fear","gratitude","guilt","pride","joy","shame","hope","envy","wrath","grief","regret","doubt","hubris","despair")
MEMORIES = ("kindness","injury","repair","achievement")
GOALS = ("help", "amends", "confront", "crown", "revenge", "secure", "reign", "rebuild")
TRAITS = ("impulsive", "reflective", "cautious")
VALUES = ("honor", "mercy", "loyalty", "glory", "freedom", "justice", "ambition", "security")
PROFILES = {
    "hero": ((3, 4, 2), (5, 4, 4, 4, 4, 4, 5, 3)),
    "mael": ((5, 1, 1), (5, 1, 2, 5, 3, 4, 5, 2)),
    "aino": ((1, 5, 4), (3, 5, 5, 1, 3, 4, 2, 5)),
}


def fact(name, *args):
    return name + "(" + ",".join(json.dumps(a) for a in args) + ")."


def profile_source(name):
    if name not in PROFILES:
        raise ValueError("unknown character")
    rows = [fact("identity", name), fact("stage", "await"),
            fact("choice", "begin", name), fact("focus", "none", name)]
    def add(predicate, *args):
        rows.append(fact(predicate, *args))

    for i, p in enumerate(ACTORS):
        add("order", i, p)
        if p != name:
            add("peer", p)
        for q in ACTORS:
            if q != p:
                add("distinct", p, q)
        add("last_event", p, "wait", p, "initial")
        for e in EMOTIONS:
            initial = 2 if (e == "anger" and {name, p} == {"hero", "mael"}) else 0
            add("emotion", e, p, initial)
        attachment = 5 if {name, p} == {"hero", "aino"} else 2
        trust = 1 if {name, p} == {"hero", "mael"} else 3
        add("bond", p, "attachment", attachment)
        add("bond", p, "trust", trust)
        add("credence", "trustworthy", p, trust)
        for m in MEMORIES:
            add("memory", m, p, 2 if m == "injury" and trust == 1 else 0)
        for g in GOALS:
            add("goal", g, p, "dormant")
            add("commitment", g, p, 0)
    traits, values = PROFILES[name]
    for k, i in zip(TRAITS, traits):
        add("trait", k, i)
    for k, i in zip(VALUES, values):
        add("value", k, i)
        add("habit", k, 0)
    for k in ("food", "rest", "companionship", "recognition"):
        add("need", k, 2)
    return "\n".join(rows) + "\n"


def brain(name):
    return parse((ROOT / "brain.pmr").read_text(encoding="utf-8")
                 + profile_source(name))
