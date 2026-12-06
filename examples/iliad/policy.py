"""Persistent local purposes and bounded lookahead over real PMR transitions.

The policy does not mutate authoritative state. Search is optimistic: it can
include steps by other agents, but execution always selects one enabled move.
"""
from collections import defaultdict
from dataclasses import dataclass
from random import Random
from petrell import Atom
from petrell.evaluator import Evaluator
from .strategy import choose_strategy, adjustment
from .values import Values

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
        elif a.name == "revenge" and a.args[0] == actor and not state[Atom("life", (a.args[1], "dead"))]:
            result.append(Purpose("revenge", a.args[1], 20))
        elif a.name == "bereaved" and a.args[0] == actor:
            result.append(Purpose("mourning", a.args[1], 20))
        elif a.name == "kin" and a.args[0] == actor:
            child = a.args[1]
            if any(x.name == "corpse" and x.args[0] == child for x in state):
                result.append(Purpose("burial", child, 18))
            elif any(x.name == "ownership" and x.args[0] == child and x.args[1] != actor for x in state):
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
        if prefix("divine_request", actor) or any(x.name == "appeal_origin" and x.args[0] == actor for x in state):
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

def lookahead(state, evaluator, decision, actor, purpose, depth=3, width=4):
    """Beam search in actual successor states; other actors are predictions."""
    baseline = progress(purpose, actor, state)
    frontier = [(state, (), 0.0)]
    best = (0.0, ())
    for _ in range(depth):
        children = []
        for current, path, _ in frontier:
            snap = evaluator.evaluate(current)
            weights = priorities(snap)
            ranked = sorted(snap.options(), key=lambda t: (
                -weights[decision(t)], str(t)))
            # Include own actions even when other agents have urgent business.
            own = [t for t in ranked if decision(t)[0] == actor][:width]
            others = [t for t in ranked if decision(t)[0] != actor][:width]
            for t in own + others:
                after = snap.apply((t,))
                ack = evaluator.evaluate(after)
                cleanup = ack.options()
                if len(cleanup) != 1:
                    raise RuntimeError("invalid simulated event acknowledgement")
                after = ack.apply(cleanup)
                steps = path + (decision(t),)
                gain = progress(purpose, actor, after) - baseline
                value = gain - .12 * len(steps) - .08 * sum(s[0] != actor for s in steps)
                children.append((after, steps, value))
                if value > best[0]:
                    best = value, steps
        if not children:
            break
        children.sort(key=lambda item: (-item[2], item[1]))
        frontier = children[:width]
    return best

class Policy:
    def __init__(self, seed):
        self.rng = Random(seed)
        self.focus = {}
        self.last = {}
        self.plans = {}
        self.strategies = {}
        self.search = None
        self.values = Values()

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
        available = [Purpose(p.name, p.target, max(1,p.strength+self.values.weight(actor,p.name)))
                     for p in purposes(state, actor)]
        available.sort(key=lambda p: (-p.strength,p.name,p.target))
        old = self.focus.get(actor)
        if available and (old not in available or available[0].strength > old.strength):
            self.focus[actor] = available[0]
        elif not available:
            self.focus.pop(actor, None)
        purpose = self.focus.get(actor)
        strategy = choose_strategy(state, actor, purpose, self.strategies.get(actor))
        self.strategies[actor] = strategy
        if old != purpose:
            self.plans.pop(actor, None)
        options = groups[actor]
        # Use a separate evaluator so speculative cache updates never replace
        # the live evaluator's current snapshot.
        if self.search is None:
            self.search = Evaluator(evaluator.rules, evaluator.clauses)
        planned = self.plans.get(actor, ())
        if planned and planned[0][0] == actor and not any(decision(t) == planned[0] for t in options):
            planned = ()
        if purpose and purpose.name != "war":
            _, candidate = lookahead(state, self.search, decision, actor, purpose)
            if candidate:
                planned = candidate
        else:
            planned = ()
        self.plans[actor] = planned
        scores = []
        for t in options:
            score = weights[decision(t)] + adjustment(strategy, actor, state, decision(t)) + self.values.adjustment(decision(t))
            if purpose:
                before = progress(purpose, actor, state)
                after = snapshot.apply((t,))
                gain = progress(purpose, actor, after)-before
                score += purpose.strength * gain / 5
            if planned and decision(t) == planned[0]:
                score += 6
            if self.last.get(actor) == decision(t):
                score *= .6
            scores.append(max(.1, score))
        choice = self.rng.choices(options, weights=[s**3 for s in scores])[0]
        self.last[actor] = decision(choice)
        for p, plan in tuple(self.plans.items()):
            if plan and plan[0] == decision(choice):
                self.plans[p] = plan[1:]
        return choice
