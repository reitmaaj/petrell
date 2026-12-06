"""Observational dramatic threads based on changes in world conditions.

No reference to Homeric plot milestones; never called by the action policy.
Thread identities are grounded conditions, not character-name associations.
"""
from dataclasses import dataclass

# Predicate -> (thread kind, key positions, question)
OPEN = {
    "request": ("supplication", (0,1,2), "Will the request be granted?"),
    "refused": ("sacred grievance", (0,1,2), "What follows from the refusal?"),
    "grievance": ("honour", (0,1), "Will the grievance be resolved?"),
    "divine_request": ("petition", (0,1), "Will the patron intervene?"),
    "divine_appeal": ("divine appeal", (0,), "Will the appeal prevail?"),
    "bargain": ("divine bargain", (0,1), "Will assistance be secured?"),
    "offer": ("embassy", (0,1), "Will the offer be accepted?"),
    "command_request": ("delegation", (0,1), "Will command be entrusted?"),
    "exposed": ("danger", (0,1), "Will the endangered warrior survive?"),
    "bereaved": ("grief", (0,1), "How will the loss change the survivor?"),
    "revenge": ("revenge", (0,1), "Will vengeance succeed?"),
    "corpse": ("burial", (0,), "Will the dead receive their due?"),
    "returned_body": ("burial", (0,), "Will the dead receive their due?"),
    "ransom_request": ("ransom", (0,1,2), "Will the body be returned?"),
    "challenge": ("duel", (0,1), "Will the challenge be answered?"),
    "duel": ("duel", (0,1), "Will the challenge be answered?"),
    "family_plea": ("family", (0,1), "Will family or public duty prevail?"),
    "truce_offer": ("peace", (0,1), "Will the opponents make peace?"),
    "counsel": ("counsel", (0,1), "Will counsel be accepted?"),
    "dream": ("dream", (0,1), "Will the dream be trusted?"),
    "armour_request": ("armour", (0,), "Will replacement armour arrive?"),
    "commission": ("armour", (1,), "Will replacement armour arrive?"),
    "forged": ("armour", (1,), "Will replacement armour arrive?"),
    "river_threat": ("river", (0,1), "Will the river's opposition prevail?"),
    "fate_choice": ("fate", (0,1), "Will affection overcome necessity?"),
}

@dataclass(frozen=True)
class Thread:
    key: tuple
    question: str
    opened: int
    updated: int
    status: str

def conditions(state):
    result = {}
    for atom,count in state.items():
        if count <= 0 or atom.name not in OPEN:
            continue
        kind, positions, question = OPEN[atom.name]
        key = (kind, *(atom.args[i] for i in positions))
        result[key] = question
    # Revenge is fulfilled only when the target has died, even if its
    # historical motive remains in authoritative state.
    dead = {a.args[0] for a,n in state.items() if n and a.name == "life" and a.args[1] == "dead"}
    for key in tuple(result):
        if key[0] == "revenge" and key[-1] in dead:
            del result[key]
    return result

class Threads:
    def __init__(self, state):
        self.active = {k:Thread(k,q,0,0,"open") for k,q in conditions(state).items()}
        self.history = []

    def advance(self, number, before, after, transition):
        old, new = conditions(before), conditions(after)
        changes = []
        # Explicit resource changes count as development even when the
        # condition survives (e.g. returned_body replaces corpse).
        changed = set()
        for atom in set(transition.lhs) ^ set(transition.rhs):
            if atom.name in OPEN:
                kind, positions, _ = OPEN[atom.name]
                changed.add((kind, *(atom.args[i] for i in positions)))
        for key in sorted(old.keys() | new.keys()):
            if key not in old:
                t = Thread(key,new[key],number,number,"opened")
                self.active[key] = t
            elif key not in new:
                prior = self.active.pop(key)
                t = Thread(key,prior.question,prior.opened,number,"ended")
            elif key in changed:
                prior = self.active[key]
                t = Thread(key,new[key],prior.opened,number,"developed")
                self.active[key] = t
            else:
                continue
            changes.append(t)
        self.history.append(tuple(changes))
        return tuple(changes)
