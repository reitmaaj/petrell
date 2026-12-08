"""Finite games: declared commands, outcome resolution, and native paths."""
from dataclasses import dataclass
from itertools import product
import json
from random import Random
from weakref import WeakKeyDictionary, WeakSet

from cat89 import FinSet, FreeCategory, DuplicateWrite, apply_transition

from .query import Evaluator, InferencePlan, index_of
from .schema import Specification, compile_specification


class InvalidTransition(RuntimeError):
    pass


def label(name, args=()):
    return name + "(" + ",".join(json.dumps(a, ensure_ascii=True) for a in args) + ")"


@dataclass(frozen=True, eq=False)
class Snapshot:
    revision: int
    values: tuple


@dataclass(frozen=True, eq=False)
class Decision:
    actor: str
    name: str
    arguments: tuple

    @property
    def symbolic(self):
        return label(self.name, tuple(v for _, v in self.arguments))


@dataclass(frozen=True)
class Event:
    """Trusted trace, never send directly to a presenter."""
    command: Decision
    outcome: str
    revealed: object
    before: Snapshot
    after: Snapshot
    arrow: object
    audience: tuple = ()

    def visible_to(self, agent, *, event_id="e1"):
        """Flat event facts; identifiers belong to one presentation frame."""
        if (agent != self.command.actor and self.revealed != "public"
                and agent not in self.audience):
            return ()
        records = [label("event", (event_id, self.command.name,
                                   self.command.actor))]
        records.extend(label("argument", (event_id, name, value))
                       for name, value in self.command.arguments)
        records.append(label("outcome", (event_id, self.outcome))
                       if self.revealed else label("attempted", (event_id,)))
        return tuple(records)


@dataclass(frozen=True)
class Observation:
    actor: str
    revision: int
    facts: tuple


class Game:
    def __init__(self, spec):
        if not isinstance(spec, Specification):
            raise TypeError("expected compiled specification")
        self.spec = spec
        self.category = FinSet()
        self._plan = InferencePlan(spec, self.category)
        # The free category of executions. Paths remain distinct even when
        # their endpoints agree. It is generated on demand, not enumerated.
        self.paths = FreeCategory()
        self.players = self.spec.types["Agent"]
        self._states = WeakSet()
        self._issued = WeakKeyDictionary()
        self._cached_state = None
        self._cached_evaluator = None
        self._fields = {f.name: (i, f) for i, f in enumerate(spec.fields)}
        values = tuple(f.initial for f in spec.fields)
        if spec.refresh:
            initial = self._refresh(values, evaluated=True)
            self._initial = self._snapshot(initial.values, 0)
            self._cached_state, self._cached_evaluator = self._initial, initial
        else:
            self._initial = self._snapshot(values, 0)

    @classmethod
    def compile(cls, raw, *, max_cells=100000):
        return cls(compile_specification(raw, max_cells=max_cells))

    def _snapshot(self, values, revision):
        s = Snapshot(revision, values)
        self._states.add(s)
        return s

    def initial_state(self):
        return self._initial

    def _require_state(self, state):
        if not isinstance(state, Snapshot) or state not in self._states:
            raise ValueError("foreign or forged snapshot")

    def _new_evaluator(self, values, previous=None):
        if previous is not None and (values is previous.values or
                                     values == previous.values):
            return previous
        return Evaluator(self.spec, self.category, values, plan=self._plan,
                         previous=previous)

    def _evaluator(self, state):
        # Reuse immutable tables even when switching to another branch.
        # The cache holds exactly one complete world, not the history.
        if self._cached_state is not state:
            self._cached_evaluator = self._new_evaluator(
                state.values, self._cached_evaluator)
            self._cached_state = state
        return self._cached_evaluator

    def _terminal(self, evaluator):
        if evaluator.scalar(self.spec.terminal):
            return True
        return (self.spec.search is not None and self.spec.search[3]
                and next(self._instances_raw(evaluator), None) is None)

    def finished(self, state):
        self._require_state(state)
        return self._terminal(self._evaluator(state))

    def _violations(self, evaluator):
        return tuple(k for k in self.spec.invariants
                     if not evaluator.invariant(k))

    def _controller(self, evaluator):
        return (None if self.spec.controller is None else
                evaluator.scalar(self.spec.controller))

    def current_controller(self, state):
        """Return the scheduled agent, or None for an uncontrolled game."""
        self._require_state(state)
        if self.spec.controller is None:
            return None
        actor = self._controller(self._evaluator(state))
        return self.spec.decode("Agent", actor)

    def _instances(self, evaluator, actor=None):
        if evaluator.scalar(self.spec.terminal):
            return
        yield from self._instances_raw(evaluator, actor)

    def _instances_raw(self, evaluator, actor=None):
        controller = self._controller(evaluator)
        if controller is not None:
            if actor is not None and actor != controller:
                return
            actor = controller
        for ri, rule in enumerate(self.spec.rules):
            fixed = {} if actor is None else {rule.by: actor}
            for row in evaluator.admissible_rows(rule, fixed):
                if self._postconditions(evaluator, rule, row):
                    yield ri, rule, row

    def _postconditions(self, evaluator, rule, row):
        if rule.ensures is None:
            return True
        source = Snapshot(0, evaluator.values)
        outcomes = self._outcomes(evaluator, rule, row)
        if not outcomes:
            raise InvalidTransition("admitted decision has no enabled outcome")
        for _, outcome in outcomes:
            after = self._apply(source, evaluator, outcome, row, evaluated=True)
            if not after.scalar(rule.ensures, row):
                return False
        return True

    def _command(self, rule, row):
        return Decision(self.spec.decode("Agent", row[rule.by]), rule.name,
                        tuple((k, self.spec.decode(t, row[k])) for k, t in rule.params))

    def decisions(self, state, agent):
        self._require_state(state)
        actor = self.spec.encode("Agent", agent)
        evaluator = self._evaluator(state)
        result = []
        for ri, rule, row in self._instances(evaluator, actor):
            command = self._command(rule, row)
            self._issued[command] = (state, ri, tuple(row.items()))
            result.append(command)
        return tuple(result)

    def autonomous_choice(self, state, menu, *, rng):
        """Rank already admitted commands using observation-safe preferences.

        With no preferences, preserve uniform seeded selection. Otherwise
        maximize the declared sum, breaking ties in stable menu order.
        """
        menu = tuple(menu)
        if not menu:
            raise InvalidTransition("empty autonomous menu")
        choices = [self._choice(state, command) for command in menu]
        if len({c.actor for c in menu}) != 1:
            raise InvalidTransition("mixed agent menu")
        if not any(rule.preferences for _, rule, _ in choices):
            return rng.choice(menu)
        evaluator = self._evaluator(state)
        scores = [0] * len(choices)
        groups = {}
        for i, (ri, rule, row) in enumerate(choices):
            groups.setdefault(ri, []).append((i, row))
        for ri, group in groups.items():
            rule = self.spec.rules[ri]
            rows = tuple(row for _, row in group)
            for condition, weight in rule.preferences:
                for (i, _), flag in zip(group, evaluator.batched_values(
                        condition, rows, rule.by)):
                    if flag:
                        scores[i] += weight
        return menu[max(range(len(menu)), key=scores.__getitem__)]

    def _choice(self, state, command):
        self._require_state(state)
        if not isinstance(command, Decision):
            raise InvalidTransition("invalid decision handle")
        record = self._issued.get(command)
        if record is None or record[0] is not state:
            raise InvalidTransition("stale or foreign decision handle")
        _, ri, items = record
        return ri, self.spec.rules[ri], dict(items)

    def _outcomes(self, evaluator, rule, row):
        return tuple((i, outcome) for i, outcome in enumerate(rule.outcomes)
                     if evaluator.scalar(outcome.when, row))

    def _refresh(self, values, previous=None, *, evaluated=False):
        """Atomic derived memory update from the provisional world.

        Every refresh reads the same provisional state, including old memory.
        A false condition retains the old cell. No update is visible early.
        """
        if not self.spec.refresh:
            return self._new_evaluator(values, previous) if evaluated else values
        evaluator = self._new_evaluator(values, previous)
        tables = list(values)
        cache = {}

        def evaluate(params, expr):
            key = (params, expr)
            if key not in cache:
                cache[key] = evaluator.eval(expr, evaluator.rows(params)).values()
            return cache[key]

        for update in self.spec.refresh:
            fi, _ = self._fields[update.field]
            enabled = evaluate(update.params, update.when)
            fresh = evaluate(update.params, update.value)
            tables[fi] = tuple(new if flag else old for flag, new, old
                               in zip(enabled, fresh, values[fi]))
        values = tuple(tables)
        return self._new_evaluator(values, evaluator) if evaluated else values

    def _audience(self, evaluator, outcome, row):
        if outcome.audience is None:
            return ()
        rows = tuple(dict(row, observer=i) for i in range(len(self.players)))
        visible = evaluator.eval(outcome.audience, rows).values()
        return tuple(a for a, yes in zip(self.players, visible) if yes)

    def _apply(self, state, evaluator, outcome, row, *, evaluated=False):
        # Compile point assignments from one pre-state. The native
        # operation owns duplicate detection and simultaneous publication.
        fields = {}
        maps = []
        writes = []
        for effect in outcome.effects:
            fi, f = self._fields[effect.field]
            indices = tuple(evaluator.scalar(x, row) for x in effect.at)
            cell = index_of(self.spec, f.args, indices)
            if fi not in fields:
                fields[fi] = len(maps)
                maps.append(evaluator.tables[f.name][1])
            writes.append((fields[fi], cell, evaluator.scalar(effect.value, row)))
        try:
            changed = apply_transition(self.category, maps, writes)
        except DuplicateWrite as exc:
            raise InvalidTransition("multiple writes to one cell") from exc
        tables = list(state.values)
        for fi, index in fields.items():
            tables[fi] = changed[index].values()
        return self._refresh(tuple(tables), evaluator, evaluated=evaluated)

    def _apply_reference(self, state, evaluator, outcome, row, *, evaluated=False):
        """Independent Python oracle retained for migration tests."""
        # Every index and new value reads the same pre-state. A duplicate
        # write is rejected rather than relying on effect-list order.
        updates = {}
        for effect in outcome.effects:
            fi, f = self._fields[effect.field]
            indices = tuple(evaluator.scalar(x, row) for x in effect.at)
            cell = index_of(self.spec, f.args, indices)
            key = fi, cell
            if key in updates:
                raise InvalidTransition("multiple writes to one cell")
            updates[key] = evaluator.scalar(effect.value, row)
        tables = list(state.values)
        changed = {}
        for (fi, cell), value in updates.items():
            if fi not in changed:
                changed[fi] = list(tables[fi])
            changed[fi][cell] = value
        for fi, table in changed.items():
            tables[fi] = tuple(table)
        return self._refresh(tuple(tables), evaluator, evaluated=evaluated)

    def _record(self, state, values, ri, row, oi, command, outcome, revealed,
                audience=(), *, evaluated=None):
        after = self._snapshot(values, state.revision + 1)
        arrow = self.paths.edge(state.values, values,
                                key=(ri, tuple(row.items()), oi))
        if evaluated is not None:
            self._cached_state, self._cached_evaluator = after, evaluated
        return after, Event(command, outcome, revealed, state, after, arrow, audience)

    def _execute(self, state, command, ri, rule, row, rng, *, deny):
        evaluator = self._evaluator(state)
        invalid = self._violations(evaluator)
        if invalid:
            raise InvalidTransition("source violates invariant: " + invalid[0])
        controller = self._controller(evaluator)
        if (self._terminal(evaluator) or
                (controller is not None and row[rule.by] != controller) or
                not evaluator.scalar(rule.guard, row, rule.by) or
                not self._postconditions(evaluator, rule, row)):
            if not deny:
                raise InvalidTransition("decision no longer admissible")
            return self._record(state, state.values, ri, row, -1,
                                command, "denied", True, evaluated=evaluator)
        outcomes = self._outcomes(evaluator, rule, row)
        if not outcomes:
            raise InvalidTransition("admitted decision has no enabled outcome")
        # No implicit probability interpretation of span multiplicities.
        pick = rng.randrange(sum(o.weight for _, o in outcomes))
        for oi, outcome in outcomes:
            if pick < outcome.weight:
                break
            pick -= outcome.weight
        successor = self._apply(state, evaluator, outcome, row, evaluated=True)
        invalid = self._violations(successor)
        if invalid:
            raise InvalidTransition("outcome violates invariant: " + invalid[0])
        return self._record(state, successor.values, ri, row, oi,
                            command, outcome.name, outcome.reveal,
                            self._audience(evaluator, outcome, row),
                            evaluated=successor)

    def execute(self, state, command, *, rng=None):
        ri, rule, row = self._choice(state, command)
        return self._execute(state, command, ri, rule, row,
                             Random() if rng is None else rng, deny=False)

    def execute_round(self, state, commands, *, rng=None, order="canonical"):
        """Serial arbitration of proposals from one frozen snapshot.

        Each actor proposes at most once. Later proposals are revalidated;
        denied proposals produce a visible denial event, not hidden effects.
        Nothing is published by this functional API until the round returns.
        """
        self._require_state(state)
        rng = Random() if rng is None else rng
        choices = [(c, *self._choice(state, c)) for c in commands]
        actors = [c.actor for c, _, _, _ in choices]
        if len(set(actors)) != len(actors):
            raise InvalidTransition("multiple proposals by one agent")
        choices.sort(key=lambda x: self.spec.encode("Agent", x[0].actor))
        if order == "random":
            rng.shuffle(choices)
        elif order != "canonical":
            raise ValueError("invalid arbitration order")
        events = []
        for command, ri, rule, row in choices:
            state, event = self._execute(state, command, ri, rule, row, rng,
                                         deny=True)
            events.append(event)
        return state, tuple(events)

    def generators(self, state):
        """Trusted semantic exploration; includes hidden execution witnesses."""
        self._require_state(state)
        e = self._evaluator(state)
        if self._violations(e):
            raise InvalidTransition("source violates invariant")
        for ri, rule, row in self._instances(e):
            outcomes = self._outcomes(e, rule, row)
            if not outcomes:
                raise InvalidTransition("admitted decision has no enabled outcome")
            for oi, outcome in outcomes:
                successor = self._apply(state, e, outcome, row, evaluated=True)
                invalid = self._violations(successor)
                if invalid:
                    raise InvalidTransition("generator violates invariant: " + invalid[0])
                yield self._record(state, successor.values, ri, row, oi,
                                   self._command(rule, row), outcome.name,
                                   outcome.reveal, self._audience(e, outcome, row))[1]

    def observe(self, state, agent):
        self._require_state(state)
        actor = self.spec.encode("Agent", agent)
        evaluator = self._evaluator(state)
        facts = []
        for f, values in zip(self.spec.fields, state.values):
            if f.visibility == "hidden" or not f.observe:
                continue
            domains = [range(self.spec.size(t)) for t in f.args]
            if f.visibility == "private":
                domains[0] = (actor,)
            for indices in product(*domains):
                args = tuple(self.spec.decode(t, i) for t, i in zip(f.args, indices))
                value = self.spec.decode(f.returns, values[index_of(self.spec, f.args, indices)])
                facts.append(label(f.name, args + (value,)))
        for key, expr in self.spec.observations.items():
            value = evaluator.scalar(expr, {"self": actor})
            facts.append(label(key, (self.spec.decode(expr.typ, value),)))
        # Export selected public derived relations as positive ground facts.
        for predicate in self.spec.predicates:
            if predicate.name not in self.spec.visible_predicates:
                continue
            rows = evaluator.rows(predicate.params)
            values = evaluator.derived[predicate.name][1].values()
            for row, valid in zip(rows, values):
                if valid:
                    args = tuple(self.spec.decode(t, row[k]) for k, t in predicate.params)
                    facts.append(label(predicate.name, args))
        return Observation(agent, state.revision, tuple(sorted(facts)))

    def verify(self, *, max_states=10000, max_transitions=100000):
        from .verify import verify
        return verify(self, max_states=max_states, max_transitions=max_transitions)

    def explore(self, *, max_states=10000, max_transitions=100000):
        from .verify import explore
        return explore(self, max_states=max_states, max_transitions=max_transitions)

    def winning_region(self, agent, goal, *, max_states=10000,
                       max_transitions=100000):
        from .strategy import winning_region
        return winning_region(self, agent, goal, max_states=max_states,
                              max_transitions=max_transitions)
