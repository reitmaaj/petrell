"""Finite exhaustive proof obligations and reachable-state analysis."""
from collections import deque
from dataclasses import dataclass
from itertools import product
from types import MappingProxyType

from cat89 import BudgetExhausted

from .game import InvalidTransition, Snapshot
from .query import EvaluationLimit


@dataclass(frozen=True)
class Finding:
    status: str
    reason: str = ""
    witness: object = None


@dataclass(frozen=True)
class Verification:
    findings: object
    states: int
    transitions: int

    @property
    def proved(self):
        return all(f.status == "proved" for f in self.findings.values())

    def require_proved(self, *names):
        names = names or tuple(self.findings)
        for name in names:
            if self.findings[name].status != "proved":
                raise InvalidTransition(name + ": " + self.findings[name].status)


def report(findings, states, transitions):
    return Verification(MappingProxyType(dict(findings)), states, transitions)


def budgets(max_states, max_transitions):
    if any(type(n) is not int or n < 1 for n in (max_states, max_transitions)):
        raise ValueError("verification budgets must be positive integers")


def valuations(game, maximum):
    """Enumerate all mutable field valuations, with static tables fixed."""
    cells = []
    count = 1
    for fi, f in enumerate(game.spec.fields):
        if not f.mutable:
            continue
        n = game.spec.size(f.returns)
        for ci in range(len(f.initial)):
            count *= n
            if count > maximum:
                return None
            if n > 1:
                cells.append((fi, ci, range(n)))
    initial = tuple(f.initial for f in game.spec.fields)

    def generate():
        for choices in product(*(r for _, _, r in cells)):
            tables = [list(t) for t in initial]
            for (fi, ci, _), v in zip(cells, choices):
                tables[fi][ci] = v
            yield tuple(tuple(t) for t in tables)

    return generate()


def witness(state, rule, row, outcome=None, after=None):
    return (state.values, rule.name, tuple(row.items()), outcome, after)


def verify(game, *, max_states, max_transitions):
    budgets(max_states, max_transitions)
    names = ("outcome_totality", "unambiguous_effects", "invariant_preservation")
    findings = {"structural": Finding("proved", "compiled nominal finite types")}
    findings.update({n: Finding("unknown", "not examined") for n in names})
    states = transitions = 0

    def fail(n, reason, w):
        if findings[n].status != "disproved":
            findings[n] = Finding("disproved", reason, w)

    try:
        initial = game.initial_state()
        invalid = game._violations(game._evaluator(initial))
        findings["initial_invariants"] = (
            Finding("disproved", "initial invariant fails", (invalid, initial.values))
            if invalid else Finding("proved"))
        space = valuations(game, max_states)
        if space is None:
            for n in names:
                findings[n] = Finding("unknown", "finite valuation space exceeds state budget")
            return report(findings, states, transitions)
        complete = True
        for values in space:
            state = Snapshot(0, values)  # internal proof object, not an issued snapshot
            states += 1
            e = game._evaluator(state)
            if game._violations(e):
                continue
            for _, rule, row in game._instances(e):
                outcomes = game._outcomes(e, rule, row)
                if not outcomes:
                    fail("outcome_totality", "admitted command has no enabled outcome",
                         witness(state, rule, row))
                for _, outcome in outcomes:
                    if transitions >= max_transitions:
                        complete = False
                        break
                    transitions += 1
                    try:
                        successor = game._apply(state, e, outcome, row, evaluated=True)
                        after = successor.values
                    except InvalidTransition:
                        fail("unambiguous_effects", "duplicate effect cell",
                             witness(state, rule, row, outcome.name))
                        continue
                    invalid = game._violations(successor)
                    if invalid:
                        fail("invariant_preservation", "outcome violates " + invalid[0],
                             witness(state, rule, row, outcome.name, after))
                if not complete:
                    break
            if not complete:
                break
        for n in names:
            if findings[n].status != "disproved":
                findings[n] = Finding("proved" if complete else "unknown",
                                      "exhaustive finite valuation check" if complete else
                                      "transition budget exhausted")
        # Undefined effects prevent a proof that every enabled outcome
        # preserves invariants, even if all well-defined effects did.
        if (findings["unambiguous_effects"].status == "disproved" and
                findings["invariant_preservation"].status == "proved"):
            findings["invariant_preservation"] = Finding("unknown", "undefined effects")
    except (EvaluationLimit, BudgetExhausted) as exc:
        findings.setdefault("initial_invariants", Finding("unknown", str(exc)))
        for n in names:
            if findings[n].status != "disproved":
                findings[n] = Finding("unknown", str(exc))
    return report(findings, states, transitions)


def explore(game, *, max_states, max_transitions):
    """Explore all reachable worlds (serial decisions, all enabled outcomes).

    No strategic claim: player scheduling and information are not quantified.
    """
    budgets(max_states, max_transitions)
    initial = game.initial_state()
    seen = {initial.values}
    todo = deque([initial.values])
    terminal = deadlock = invalid = None
    transitions = 0
    complete = True
    try:
        while todo and complete:
            values = todo.popleft()
            state = Snapshot(0, values)
            e = game._evaluator(state)
            if game._violations(e):
                invalid = values
                complete = False
                break
            if game._terminal(e):
                terminal = values
                continue
            enabled = False
            for _, rule, row in game._instances(e):
                outcomes = game._outcomes(e, rule, row)
                if not outcomes:
                    invalid = witness(state, rule, row)
                    continue
                for _, outcome in outcomes:
                    if transitions >= max_transitions:
                        complete = False
                        break
                    enabled = True
                    transitions += 1
                    try:
                        after = game._apply(state, e, outcome, row)
                    except InvalidTransition:
                        invalid = witness(state, rule, row, outcome.name)
                        continue
                    if after not in seen:
                        if len(seen) >= max_states:
                            complete = False
                            break
                        seen.add(after)
                        todo.append(after)
                if not complete:
                    break
            if not enabled and complete:
                deadlock = values
    except (EvaluationLimit, BudgetExhausted):
        complete = False

    def absent_or_witness(value, description):
        if value is not None:
            return Finding("disproved", description, value)
        return Finding("proved" if complete else "unknown")

    if invalid is not None:
        complete = False
    return report({
        "reachable_safety": absent_or_witness(invalid, "invalid reachable state or execution"),
        "deadlock_freedom": absent_or_witness(deadlock, "reachable nonterminal deadlock"),
        "terminal_reachability": (Finding("proved", "reachable terminal", terminal)
                                  if terminal is not None else
                                  Finding("disproved" if complete else "unknown",
                                          "no terminal reached")),
    }, len(seen), transitions)
