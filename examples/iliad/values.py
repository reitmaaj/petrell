"""Read-only presentation of PMR affect updates."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Change:
    actor: str
    value: str
    before: int
    after: int
    reason: str

def observe(before, after, event):
    reasons = {a.args[1]:a.args[2] for a in before
               if a.name == "appraisal_reason" and a.args[0] == event[1]}
    old = {a.args[:2]:a.args[2] for a in before if a.name == "affect"}
    new = {a.args[:2]:a.args[2] for a in after if a.name == "affect"}
    return tuple(Change(*key,old[key],new[key],reasons.get(key[1],event[1]))
                 for key in sorted(old.keys() & new.keys()) if old[key] != new[key])
