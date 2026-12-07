"""Bounded perfect-information reachability games, evaluated in FinSet.

The controller owns the next choice; nondeterministic outcomes are
adversarial for guarantees. This is not a partial-information policy solver.
"""
from collections import deque
from dataclasses import dataclass

from cat89 import BudgetExhausted

from .game import Snapshot, InvalidTransition
from .query import EvaluationLimit, Evaluator
from .verify import budgets


@dataclass(frozen=True)
class WinningRegion:
    status: str
    initial_winning: object
    states: int
    winning: int
    strategy: tuple = ()
    reason: str = ""


class ArenaLimit(RuntimeError):
    pass


def build_arena(game, goal, max_states, max_transitions):
    initial = game.initial_state().values
    index = {initial: 0}
    worlds = [initial]
    todo = deque([0])
    decisions = []
    owners = []
    targets = []
    source = []
    parent = []
    destination = []
    while todo:
        i = todo.popleft()
        values = worlds[i]
        state = Snapshot(0, values)
        e = game._evaluator(state)
        if game._violations(e):
            raise InvalidTransition("reachable world violates invariant")
        owners.append(game._controller(e))
        targets.append(bool(e.scalar(goal)))
        for _, rule, row in game._instances(e):
            outcomes = game._outcomes(e, rule, row)
            if not outcomes:
                raise InvalidTransition("admitted decision has no enabled outcome")
            di = len(decisions)
            command = game._command(rule, row)
            source.append(i)
            decisions.append(command.symbolic)
            for _, outcome in outcomes:
                if len(destination) >= max_transitions:
                    raise ArenaLimit("execution budget exhausted")
                after = game._apply(state, e, outcome, row)
                if after not in index:
                    if len(worlds) >= max_states:
                        raise ArenaLimit("world budget exhausted")
                    index[after] = len(worlds)
                    worlds.append(after)
                    todo.append(index[after])
                parent.append(di)
                destination.append(index[after])
    return worlds, decisions, owners, targets, source, parent, destination


def solve_arena(game, actor, arena):
    worlds, commands, owners, goals, source, parent, destination = arena
    c = game.category
    logic = c.logic()
    w = c.ordinal(len(worlds))
    d = c.ordinal(len(commands))
    e = c.ordinal(len(parent))
    s = c.function(d, w, source)
    p = c.function(e, d, parent)
    t = c.function(e, w, destination)
    goal = logic.characteristic(goals)
    own = logic.characteristic(o == actor for o in owners)
    opponent = logic.negate(own)
    enabled = logic.exists(s, logic.top(d))
    ranks = {i: 0 for i, g in enumerate(goals) if g}
    iteration = 0

    def step(z):
        nonlocal iteration
        # A decision is good if every execution reaches z. Arena construction
        # guarantees nonempty execution fibres.
        good = logic.forall(p, logic.reindex(t, z))
        can = logic.meet(own, logic.exists(s, good))
        must = logic.meet(opponent, logic.meet(enabled, logic.forall(s, good)))
        result = logic.join(goal, logic.join(can, must))
        iteration += 1
        for i, value in enumerate(result.values()):
            if value and i not in ranks:
                ranks[i] = iteration
        return result

    fixed, _ = c.fixed_point(goal, step, len(worlds) + 1)
    winning = fixed.values()
    successors = [[] for _ in commands]
    for di, wi in zip(parent, destination):
        successors[di].append(wi)
    strategy = {}
    for di, wi in enumerate(source):
        if (owners[wi] == actor and wi in ranks and ranks[wi] > 0
                and all(j in ranks and ranks[j] < ranks[wi] for j in successors[di])):
            strategy.setdefault(wi, commands[di])
    return WinningRegion("proved", bool(winning[0]), len(worlds), sum(winning),
                         tuple((worlds[i], command) for i, command in sorted(strategy.items())))


def winning_region(game, agent, goal, *, max_states, max_transitions):
    budgets(max_states, max_transitions)
    if game.spec.controller is None:
        raise ValueError("strategy analysis requires an explicit public turn controller")
    actor = game.spec.encode("Agent", agent)
    if goal not in game.spec.goals:
        raise ValueError("unknown declared goal")
    try:
        arena = build_arena(game, game.spec.goals[goal], max_states, max_transitions)
        return solve_arena(game, actor, arena)
    except (ArenaLimit, EvaluationLimit, BudgetExhausted) as exc:
        return WinningRegion("unknown", None, 0, 0, reason=str(exc))
    except InvalidTransition as exc:
        return WinningRegion("invalid", None, 0, 0, reason=str(exc))
