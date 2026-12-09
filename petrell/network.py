"""Bulk-synchronous networks of local PMR + Datalog components."""
from collections import Counter, OrderedDict
from dataclasses import dataclass
from .pmr import Atom, Document, Transition
from .evaluator import Evaluator
from .computation.pmr import ComputationComponent


def first(options):
    return options[0]


def maximal_batch(state, options, select=first):
    """Greedy maximal compatible subset of distinct instances."""
    remaining = state.copy()
    demands = {t: Counter(t.lhs) for t in dict.fromkeys(options)}
    eligible = OrderedDict((t, d) for t, d in demands.items()
                           if all(remaining[a] >= n for a, n in d.items()))
    dependents = {}
    for t, demand in eligible.items():
        for a, n in demand.items():
            dependents.setdefault(a, []).append((n, t))
    for entries in dependents.values():
        entries.sort(key=lambda item: item[0])
    selected = []
    while eligible:
        chosen = next(iter(eligible)) if select is first else select(tuple(eligible))
        if chosen not in eligible:
            raise ValueError('selector returned an ineligible transition')
        selected.append(chosen)
        for a, n in eligible.pop(chosen).items():
            remaining[a] -= n
            entries = dependents[a]
            while entries and entries[-1][0] > remaining[a]:
                _, t = entries.pop()
                eligible.pop(t, None)
    return tuple(selected)


def choose_first(name, state, options):
    return options[0]


@dataclass(frozen=True)
class Policy:
    """Local selector returning a transition, compatible batch, or None."""
    select: object = choose_first
    budget: int = 1

    def __post_init__(self):
        if not callable(self.select) or not isinstance(self.budget, int) or self.budget < 0:
            raise ValueError('invalid local policy')


def parallel_policy(budget=1, select=first):
    return Policy(lambda name, state, options: maximal_batch(state, options, select), budget)


@dataclass(frozen=True)
class Component:
    document: Document
    policy: Policy = Policy()


@dataclass(frozen=True)
class WaveEvent:
    """Immutable local wave published only when its enclosing barrier commits."""
    component: str
    epoch: int
    before: tuple
    after: tuple
    transitions: tuple


class Network:
    """All committed states advance together at a communication barrier.

    Components are named; channels are directed (source, destination) pairs.
    Omitted channels permit every pair, including self-messages. No node has
    a privileged role. Execution is single-threaded, with synchronous semantics.
    """
    def __init__(self, components, channels=None):
        if not all(type(n) is str and n for n in components):
            raise ValueError('invalid component name')
        try:
            for name in components:
                name.encode('utf-8')
        except UnicodeError as exc:
            raise ValueError('invalid component name') from exc
        self.names = tuple(sorted(components))
        self._components = {n: (c if isinstance(c, (Component, ComputationComponent)) else Component(c))
                            for n, c in components.items()}
        self._states = {n: (Counter() if isinstance(c, ComputationComponent)
                            else Counter(c.document.facts)) for n, c in self._components.items()}
        for c in self._components.values():
            if isinstance(c, ComputationComponent):
                continue
            if any(h.head.name in ('send', 'recv') for h in c.document.clauses):
                raise ValueError('message predicates cannot be derived')
            if any(a.name == 'send' for a in c.document.facts):
                raise ValueError('initial send facts are not supported')
        self.channels = frozenset((a, b) for a in self.names for b in self.names) if channels is None else frozenset(channels)
        if any(not isinstance(edge, tuple) or len(edge) != 2 or any(n not in self._components for n in edge)
               for edge in self.channels):
            raise ValueError('invalid channel')
        self._evaluators = {n: Evaluator(c.document.rules, c.document.clauses)
                            for n, c in self._components.items()
                            if not isinstance(c, ComputationComponent)}
        for name, component in self._components.items():
            if isinstance(component, ComputationComponent):
                for source, _ in component.bindings:
                    if (source not in self._evaluators or (source, name) not in self.channels
                            or (name, source) not in self.channels):
                        raise ValueError('computation binding requires bidirectional PMR channel')
        self._phase = None
        self.epoch = 0
        self._trace_names = frozenset()
        self._committed_trace = []

    def configure_trace(self, components=()):
        """Opt into local-wave capture for selected components; discard old events."""
        names = frozenset(components)
        if names - set(self.names):
            raise ValueError('invalid trace component')
        if self._phase is not None:
            if names or self._phase._busy:
                raise ValueError('cannot enable trace during an open phase')
            # Stopping an observer must not retain an unpublished trace.
            self._phase._trace.clear()
        self._trace_names = names
        self._committed_trace.clear()

    def drain_trace(self):
        """Take committed events only. An open phase remains private."""
        events = tuple(self._committed_trace)
        self._committed_trace.clear()
        return events

    def derived_at(self, name, state):
        """Evaluate a caller-owned local snapshot, including staged selector state."""
        return (self._evaluators[name].evaluate(state).derived if name in self._evaluators
                else self._no_derived(name))

    def state(self, name):
        return self._states[name].copy()

    def _no_derived(self, name):
        if name not in self._components:
            raise KeyError(name)
        return frozenset()

    def _derived(self, name, state):
        return (self._evaluators[name].evaluate(state, trusted=True).derived
                if name in self._evaluators else self._no_derived(name))

    def derived(self, name):
        return self._derived(name, self._states[name])

    def _options(self, name, state):
        if name not in self._evaluators:
            self._no_derived(name)
            return ()
        return self._evaluators[name].evaluate(state, trusted=True).options()

    def options(self, name):
        return self._options(name, self._states[name])

    def _rewrite(self, name, state, batch):
        local = self._evaluators[name].evaluate(state, trusted=True).apply(batch)
        outgoing = {}
        for atom in dict.fromkeys(a for t in batch for a in t.rhs if a.name == 'send'):
            count = local[atom]
            if len(atom.args) < 2:
                raise ValueError('send requires destination and topic')
            dest, topic, *payload = atom.args
            if (not isinstance(dest, str) or not isinstance(topic, str)
                    or (name, dest) not in self.channels):
                raise ValueError('invalid message route')
            target = self._components[dest]
            if isinstance(target, ComputationComponent):
                if topic != 'compute' or count != 1:
                    raise ValueError('invalid computation message')
                message = target.capture(name, payload, state, self._derived(name, state))
            else:
                message = Atom('recv', (name, topic, *payload))
            outgoing.setdefault(dest, Counter())[message] += count
            del local[atom]
        return local, outgoing

    def begin(self, active=None):
        """Open a barrier transaction over an optional subset of components."""
        if self._phase is not None:
            raise ValueError('a superstep is already open')
        names = self.names if active is None else tuple(sorted(set(active)))
        if any(n not in self._components for n in names):
            raise ValueError('unknown active component')
        self._phase = Phase(self, names)
        return self._phase

    def superstep(self, active=None, *, policies=None):
        """Run local policies and exchange messages atomically; return wave counts."""
        phase = self.begin(active)
        try:
            policies = {} if policies is None else policies
            if set(policies) - set(phase.active):
                raise ValueError('policy override for inactive component')
            counts = {n: phase.advance(n, policies.get(n)) for n in phase.active}
            phase.commit()
            return counts
        except BaseException:
            phase.abort()
            raise


class Phase:
    """Staged local evolution. No staged state or message is committed yet."""
    def __init__(self, network, active):
        self._network = network
        self.active = active
        self._states = {n: network._states[n] for n in active}
        self._outbox = {}
        self._busy = False
        self._trace = []

    def _check(self):
        if self._network._phase is not self or self._busy:
            raise ValueError('phase is closed or executing a selector')

    def state(self, name):
        self._check()
        return self._states[name].copy()

    def options(self, name):
        self._check()
        return self._network._options(name, self._states[name])

    def derived(self, name):
        self._check()
        return self._network._derived(name, self._states[name])

    def advance(self, name, policy=None):
        """Run up to policy.budget local waves; None/empty selection stops early."""
        self._check()
        component = self._network._components[name]
        if isinstance(component, ComputationComponent):
            if policy is not None:
                raise ValueError('PMR policy cannot select computation results')
            before = self._states[name]
            self._busy = True
            try:
                after, outgoing = component.advance(name, before)
                self._states[name] = after
                for dest, inbox in outgoing.items():
                    self._outbox.setdefault(dest, Counter()).update(inbox)
                if before != after and name in self._network._trace_names:
                    self._trace.append(WaveEvent(name, self._network.epoch + 1,
                                                 tuple(before.items()), tuple(after.items()), ()))
                return int(before != after)
            finally:
                self._busy = False
        if policy is None:
            policy = component.policy
        state = self._states[name]
        completed = 0
        self._busy = True
        try:
            for _ in range(policy.budget):
                options = self._network._options(name, state)
                if not options:
                    break
                chosen = policy.select(name, state.copy(), options)
                if chosen is None:
                    break
                batch = (chosen,) if isinstance(chosen, Transition) else tuple(chosen)
                if not batch:
                    break
                enabled = set(options)
                if any(t not in enabled for t in batch):
                    raise ValueError('not an enabled local transition')
                before = state
                state, outgoing = self._network._rewrite(name, state, batch)
                if name in self._network._trace_names:
                    self._trace.append(WaveEvent(name, self._network.epoch + 1,
                                                 tuple(before.items()), tuple(state.items()), batch))
                self._states[name] = state
                for dest, inbox in outgoing.items():
                    self._outbox.setdefault(dest, Counter()).update(inbox)
                completed += 1
            return completed
        finally:
            self._busy = False

    def commit(self):
        """Publish local states and all routed messages as one barrier."""
        self._check()
        net = self._network
        states = dict(net._states)
        states.update(self._states)
        for dest, inbox in self._outbox.items():
            states[dest] = states[dest].copy()
            states[dest].update(inbox)
        net._states = states
        net.epoch += 1
        net._committed_trace.extend(self._trace)
        net._phase = None

    def abort(self):
        """Discard every staged change and outgoing message."""
        self._check()
        self._network._phase = None
