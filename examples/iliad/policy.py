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
from .deliberation import Portfolio, utility, identity

@dataclass(frozen=True)
class Purpose:
    name: str
    target: str
    strength: int

def purposes(snapshot, actor):
    result = {}
    for a in snapshot.derived:
        if a.name == "goal_strength" and a.args[0] == actor:
            _, name, target, strength = a.args
            key = name, target
            result[key] = max(result.get(key, 0), strength)
    return sorted((Purpose(g,t,w) for (g,t),w in result.items()),
                  key=lambda p: (-p.strength,p.name,p.target))


def progress_view(snapshot):
    result = {}
    for a in snapshot.derived:
        if a.name == "goal_progress":
            p,g,t,rank,value = a.args
            key = p,g,t
            result[key] = max(result.get(key, (-1,0)), (rank,value))
    return lambda purpose,actor: result.get((actor,purpose.name,purpose.target), (0,0))[1]/12


def tradeoffs(actor, portfolio, before, after):
    b,a = progress_view(before),progress_view(after)
    from .deliberation import Tradeoff
    return tuple(Tradeoff(p.name,p.target,p.strength,a(p,actor)-b(p,actor))
                 for p in portfolio)


def priorities(snapshot):
    weights = defaultdict(lambda: 1)
    for a in snapshot.derived:
        if a.name == "priority":
            weights[a.args[:3]] = max(weights[a.args[:3]], a.args[3])
    return weights

def lookahead(state, evaluator, decision, actor, purpose, depth=3, width=4, portfolio=None):
    """Beam search in actual successor states; other actors are predictions."""
    portfolio = portfolio or (purpose,)
    initial = evaluator.evaluate(state)
    local_predicates = {a.args[0] for a in state if a.name == "search_local"}
    frontier = [(state, (), 0.0)]
    best = (0.0, ())
    for _ in range(depth):
        children = []
        for current, path, _ in frontier:
            snap = evaluator.evaluate(current)
            weights = priorities(snap)
            possible = snap.options()
            local = [t for t in possible if any(a.name in local_predicates for a in t.lhs)]
            ranked = sorted(local or possible, key=lambda t: (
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
                gain = utility(tradeoffs(actor,portfolio,initial,evaluator.evaluate(after)))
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
        self.portfolio = Portfolio()
        self.last_tradeoffs = ()
        self.last_strategy_change = None

    def choose(self, state, snapshot, evaluator, decision, *, options=None):
        # Select among actors, then among their options. A large number of
        # equivalent groundings must not give an actor extra initiative.
        groups = defaultdict(list)
        weights = priorities(snapshot)
        for t in snapshot.options() if options is None else options:
            groups[decision(t)[0]].append(t)
        actors = sorted(groups)
        initiative = [max(weights[decision(t)] for t in groups[a])**3 for a in actors]
        actor = self.rng.choices(actors, weights=initiative)[0]
        available = purposes(snapshot, actor)
        available = self.portfolio.revise(actor,available)
        old = self.focus.get(actor)
        if available:
            retained = next((p for p in available if old and identity(p)==identity(old)),None)
            self.focus[actor] = retained if retained and retained.strength+2 >= available[0].strength else available[0]
        elif not available:
            self.focus.pop(actor, None)
        purpose = self.focus.get(actor)
        previous_strategy = self.strategies.get(actor)
        strategy = choose_strategy(snapshot, actor, purpose, previous_strategy)
        self.strategies[actor] = strategy
        self.last_strategy_change = (actor,previous_strategy,strategy) if previous_strategy != strategy else None
        if previous_strategy != strategy or (identity(old) if old else None) != (identity(purpose) if purpose else None):
            self.plans.pop(actor, None)
        options = groups[actor]
        # Use a separate evaluator so speculative cache updates never replace
        # the live evaluator's current snapshot.
        if self.search is None:
            self.search = Evaluator(evaluator.rules, evaluator.clauses)
        planned = self.plans.get(actor, ())
        if planned and planned[0][0] == actor and not any(decision(t) == planned[0] for t in options):
            planned = ()
        excluded = {a.args[0] for a in state if a.name == "search_exclude_goal"}
        suspended = {a.args[0] for a in state if a.name == "search_suspend"}
        if purpose and any(p.name not in excluded for p in available) and not any(a.name in suspended for a in state):
            _, candidate = lookahead(state, self.search, decision, actor, purpose, portfolio=available)
            if candidate:
                planned = candidate
        else:
            planned = ()
        self.plans[actor] = planned
        scores = []
        value_bonuses = {(a.args[0],a.args[1]): a.args[2] for a in snapshot.derived if a.name == "value_bonus"}
        strategy_bonuses = {(a.args[0],a.args[1]): a.args[2] for a in state if a.name == "strategy_bonus"}
        target_bonuses = {(a.args[0],a.args[1]): a.args[2] for a in state if a.name == "strategy_target_bonus"}
        for t in options:
            score = weights[decision(t)] + adjustment(strategy, decision(t), strategy_bonuses, target_bonuses) + value_bonuses.get((actor,decision(t)[1]),0)
            if available:
                after = snapshot.apply((t,))
                score += 4 * utility(tradeoffs(actor,available,snapshot,self.search.evaluate(after)))
            if planned and decision(t) == planned[0]:
                score += 6
            if self.last.get(actor) == decision(t):
                score *= .6
            scores.append(max(.1, score))
        choice = self.rng.choices(options, weights=[s**3 for s in scores])[0]
        self.last_tradeoffs = tradeoffs(actor,available,snapshot,self.search.evaluate(snapshot.apply((choice,))))
        self.last[actor] = decision(choice)
        for p, plan in tuple(self.plans.items()):
            if plan and plan[0] == decision(choice):
                self.plans[p] = plan[1:]
        return choice
