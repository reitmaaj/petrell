"""Barrier-synchronized communicating PMR instances; semantic parallelism."""
from collections import Counter
from .pmr import Atom, apply, closure, infer


def first(options):
    return options[0]


def maximal_batch(state, options, select=first):
    """Select a maximal compatible subset of distinct instances, not a maximum."""
    remaining = state.copy()
    candidates = list(dict.fromkeys(options))
    selected = []
    while candidates:
        eligible = tuple(t for t in candidates if all(remaining[a] >= n for a, n in Counter(t.lhs).items()))
        if not eligible:
            break
        chosen = select(eligible)
        if chosen not in eligible:
            raise ValueError('world selector returned an ineligible transition')
        selected.append(chosen)
        remaining -= Counter(chosen.lhs)
        candidates.remove(chosen)
    return tuple(selected)


class Game:
    def __init__(self, world, brains):
        if 'world' in brains or not all(isinstance(p, str) and p for p in brains):
            raise ValueError('invalid player name')
        docs = {'world': world, **brains}
        self.players = tuple(sorted(brains))
        self._states = {p: Counter(d.facts) for p, d in docs.items()}
        self._rules = {p: d.rules for p, d in docs.items()}
        self._clauses = {p: d.clauses for p, d in docs.items()}
        if any(c.head.name in ('send', 'recv') for d in docs.values() for c in d.clauses):
            raise ValueError('message predicates cannot be derived')
        if any(a.name == 'send' for s in self._states.values() for a in s):
            raise ValueError('initial send facts are not supported')
        self._pending = {}
        self._resolving = False

    def state(self, component):
        return self._states[component].copy()

    def derived(self, component):
        return closure(self._states[component], self._clauses[component])

    def _options(self, component, state):
        return tuple(infer(state, self._rules[component], self._clauses[component]))

    def options(self, component):
        return self._options(component, self._states[component])

    def _rewrite(self, component, state, transitions):
        local = apply(state, *transitions, clauses=self._clauses[component])
        deliveries = {}
        for atom, count in list(local.items()):
            if atom.name != 'send':
                continue
            if len(atom.args) < 2:
                raise ValueError('send requires destination and topic')
            dest, topic, *payload = atom.args
            if (not isinstance(dest, str) or not isinstance(topic, str)
                    or dest not in self._states or dest == component
                    or (component != 'world' and dest != 'world')):
                raise ValueError('invalid message route')
            inbox = deliveries.setdefault(dest, Counter())
            inbox[Atom('recv', (component, topic, *payload))] += count
            del local[atom]
        return local, deliveries

    @staticmethod
    def _merge(outbox, deliveries):
        for dest, inbox in deliveries.items():
            outbox.setdefault(dest, Counter()).update(inbox)

    @staticmethod
    def _deliver(states, outbox):
        for dest, inbox in outbox.items():
            states[dest].update(inbox)

    def step(self, component, transition):
        """Manual immediate step, outside the synchronized game scheduler."""
        if self._resolving:
            raise ValueError('resume world resolution before manual steps')
        if transition not in self.options(component):
            raise ValueError('not an enabled local transition')
        local, deliveries = self._rewrite(component, self._states[component], (transition,))
        self._states[component] = local
        self._deliver(self._states, deliveries)

    def world_phase(self, budget, select=first):
        """Execute parallel waves; publish responses only at world quiescence.

        Return the number of waves. On budget exhaustion, retain the world
        and unpublished outbox; resume with world_phase before another round.
        """
        if budget < 0:
            raise ValueError('negative budget')
        self._resolving = True
        for i in range(budget + 1):
            options = self.options('world')
            if not options:
                self._deliver(self._states, self._pending)
                self._pending = {}
                self._resolving = False
                return i
            if i == budget:
                return budget
            batch = maximal_batch(self._states['world'], options, select)
            local, deliveries = self._rewrite('world', self._states['world'], batch)
            self._states['world'] = local
            self._merge(self._pending, deliveries)

    def round(self, select_player, world_budget=100, select_world=first, *, brain_budget=1):
        """Stage independent brain turns, commit together, then resolve world.

        A selector may return None to commit its turn. Exceptions before the
        barrier discard all staged brain changes and outgoing messages.
        """
        if brain_budget <= 0 or world_budget < 0:
            raise ValueError('invalid brain or world budget')
        if self._resolving or self.options('world'):
            raise ValueError('world must quiesce before brain turns')
        staged = {p: s.copy() for p, s in self._states.items()}
        outbox = {}
        for p in self.players:
            for _ in range(brain_budget):
                options = self._options(p, staged[p])
                if not options:
                    break
                chosen = select_player(p, staged[p].copy(), options)
                if chosen is None:
                    break
                if chosen not in options:
                    raise ValueError('not an enabled local transition')
                staged[p], deliveries = self._rewrite(p, staged[p], (chosen,))
                self._merge(outbox, deliveries)
        self._deliver(staged, outbox)
        self._states = staged
        return self.world_phase(world_budget, select_world)
