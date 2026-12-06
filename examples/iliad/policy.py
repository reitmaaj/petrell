"""Persistent local purposes and bounded lookahead over real PMR transitions.

The policy does not mutate authoritative state. Search is optimistic: it can
include steps by other agents, but execution always selects one enabled move.
"""
from collections import defaultdict
from dataclasses import dataclass
from random import Random

@dataclass(frozen=True)
class Purpose:
    name: str
    target: str
    strength: int

def purposes(state, actor):
    result = []
    for a in state:
        if a.name == "grievance" and a.args[0] == actor:
            result.append(Purpose("honour", a.args[1], 12))
        elif a.name == "revenge" and a.args[0] == actor:
            result.append(Purpose("revenge", a.args[1], 20))
        elif a.name == "bereaved" and a.args[0] == actor:
            result.append(Purpose("mourning", a.args[1], 20))
        elif a.name == "kin" and a.args[0] == actor:
            child = a.args[1]
            if any(x.name == "corpse" and x.args[0] == child for x in state):
                result.append(Purpose("burial", child, 18))
            elif any(x.name == "ownership" and x.args[0] == child for x in state):
                result.append(Purpose("liberation", child, 14))
        elif a.name == "bond" and a.args[0] == actor:
            if any(x.name == "corpse" and x.args[0] == a.args[1] for x in state):
                result.append(Purpose("burial", a.args[1], 19))
        elif a.name == "divine_allegiance" and a.args[0] == actor:
            result.append(Purpose("aid", a.args[1], 10))
        elif a.name == "side" and a.args[0] == actor and a.args[1] != "neutral":
            result.append(Purpose("war", a.args[1], 5))
    return sorted(set(result), key=lambda p: (-p.strength, p.name, p.target))

def progress(purpose, actor, state):
    def exists(name, *args):
        return any(a.name == name and a.args == args for a in state)
    def prefix(name, *args):
        return any(a.name == name and a.args[:len(args)] == args for a in state)
    name, target = purpose.name, purpose.target
    if name == "honour":
        if exists("reconciled", actor, target):
            return 5
        if not exists("grievance", actor, target):
            return 4
        if prefix("divine_request", actor) or prefix("divine_appeal", "thetis"):
            return 3
        if exists("service", actor, "withdrawn"):
            return 2
        return 0
    if name == "revenge":
        if exists("life", target, "dead"):
            return 5
        return 2 if exists("service", actor, "active") else 0
    if name == "mourning":
        return 5 if exists("mourning", actor) else 0
    if name == "burial":
        if exists("buried", target):
            return 5
        if prefix("returned_body", target):
            return 4
        if any(a.name == "ransom_request" and a.args[0] == actor and a.args[2] == target for a in state):
            return 2
        return 0
    if name == "liberation":
        if exists("ownership", target, actor):
            return 5
        if prefix("request", actor):
            return 2
        if prefix("refused", actor):
            return 1
        return 0
    pressure = next((a.args[0] for a in state if a.name == "pressure"), 0)
    if name == "aid":
        if target == "achaean":
            if prefix("bargain", actor):
                return 1
            if any(a.name == "aid" and a.args[1] == actor for a in state):
                return 2
            if exists("divine_rule", "open"):
                return 3 + (12-pressure)/12
        return 0
    if name == "war":
        return pressure/3 if target == "trojan" else (12-pressure)/3
    return 0

def priorities(snapshot):
    weights = defaultdict(lambda: 1)
    for a in snapshot.derived:
        if a.name == "priority":
            weights[a.args[:3]] = max(weights[a.args[:3]], a.args[3])
    return weights

class Policy:
    def __init__(self, seed):
        self.rng = Random(seed)
        self.focus = {}
        self.last = {}

    def choose(self, state, snapshot, evaluator, decision):
        # Select among actors, then among their options. A large number of
        # equivalent groundings must not give an actor extra initiative.
        groups = defaultdict(list)
        weights = priorities(snapshot)
        for t in snapshot.options():
            groups[decision(t)[0]].append(t)
        actors = sorted(groups)
        initiative = [max(weights[decision(t)] for t in groups[a])**3 for a in actors]
        actor = self.rng.choices(actors, weights=initiative)[0]
        available = purposes(state, actor)
        old = self.focus.get(actor)
        if available and (old not in available or available[0].strength > old.strength):
            self.focus[actor] = available[0]
        elif not available:
            self.focus.pop(actor, None)
        purpose = self.focus.get(actor)
        options = groups[actor]
        scores = []
        for t in options:
            score = weights[decision(t)]
            if purpose:
                before = progress(purpose, actor, state)
                after = snapshot.apply((t,))
                gain = progress(purpose, actor, after)-before
                score += purpose.strength * gain / 5
            if self.last.get(actor) == decision(t):
                score *= .6
            scores.append(max(.1, score))
        choice = self.rng.choices(options, weights=[s**3 for s in scores])[0]
        self.last[actor] = decision(choice)
        return choice
