"""Finite representation discovery over an actual reachable mechanics graph.

An administrative research operation, not a player observation API. Requires
a deterministic, pure engine with a finite closed reachable state graph.
Features are explicitly supplied observation/representation functions.
"""
from collections import deque
from dataclasses import dataclass
import json

from .finite_information import FiniteModel
from .mechanics import MechanicsError, Inconclusive, digest, strings


STATE = "NativeState"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Analysis:
    engine_identity: str
    model: FiniteModel
    representations: tuple
    states: int
    edges: int

    def codec(self, names):
        names = self.model.grouping(names)
        if STATE in names:
            raise MechanicsError("native state cannot be a candidate feature")
        if self.model.equivalent(names, (STATE,)) is not None:
            raise MechanicsError("not a lossless state representation")
        return Codec(self.engine_identity, names,
                     self.model.realization((STATE,), names),
                     self.model.realization(names, (STATE,)))

    def rosetta_diagram(self):
        # The complete finite model is the external semantic justification.
        from .rosetta import _dependency
        core, _, _ = _dependency()
        diagram = core.Diagram()
        for name in self.model.columns:
            diagram.add_square(name)
        for group in self.representations:
            if self.model.equivalent(tuple(group), (STATE,)) is not None:
                raise MechanicsError("unverified representation")
            diagram.declare(group, (STATE,))
        return diagram


@dataclass(frozen=True)
class Codec:
    engine_identity: str
    names: tuple
    forward: dict
    backward: dict

    def encode(self, engine, state):
        if engine.identity != self.engine_identity:
            raise MechanicsError("codec belongs to a different engine")
        key = (canonical(engine.snapshot(state)),)
        if key not in self.forward:
            raise MechanicsError("state outside discovered domain")
        return self.forward[key]

    def decode(self, engine, representation):
        if engine.identity != self.engine_identity:
            raise MechanicsError("codec belongs to a different engine")
        key = tuple(representation)
        if key not in self.backward:
            raise MechanicsError("representation outside discovered domain")
        return engine.restore(json.loads(self.backward[key][0]))


def discover(engine, initial, features, *, max_states=10000, max_edges=100000,
             max_subsets=10000):
    """Enumerate the complete reachable graph and find minimal lossless features.

    A budget-exhausted traversal returns no candidates. Caller-supplied feature
    functions must be pure and deterministic. The engine's snapshot contract
    must faithfully identify state, and the decision menu must be complete.
    Engines with declared external capabilities are rejected here.
    """
    if getattr(engine, "capabilities", None):
        raise MechanicsError("representation discovery requires pure mechanics")
    if any(type(n) is not int or n <= 0 for n in (max_states, max_edges, max_subsets)):
        raise MechanicsError("invalid graph/discovery budget")
    names = tuple(sorted(strings(tuple(features), "feature names")))
    if STATE in names or any(not callable(features[n]) for n in names):
        raise MechanicsError("invalid representation features")
    key = canonical(engine.snapshot(initial))
    queue = deque([(initial, key)])
    seen = {key}
    rows = []
    edges = 0
    while queue:
        state, state_key = queue.popleft()
        values = tuple(features[name](engine, state) for name in names)
        if any(not isinstance(value, str) for value in values):
            raise MechanicsError("representation feature must return a string")
        rows.append(values + (state_key,))
        actor = engine.turn(state)
        if actor is None:
            continue
        for decision in engine.decisions(state, actor):
            if edges == max_edges:
                raise Inconclusive("representation graph edge budget exhausted")
            edges += 1
            child = engine.advance(state, actor, decision)
            child_key = canonical(engine.snapshot(child))
            if child_key not in seen:
                if len(seen) == max_states:
                    raise Inconclusive("representation graph state budget exhausted")
                seen.add(child_key)
                queue.append((child, child_key))
    model = FiniteModel(names + (STATE,), rows)
    candidates = model.minimal_determinants((STATE,), names, max_subsets=max_subsets)
    # The reverse implication matters too. Exact snapshots and pure features
    # should guarantee it, but independently check both directions.
    if any(model.equivalent(tuple(group), (STATE,)) is not None for group in candidates):
        raise MechanicsError("feature values do not follow from native state")
    return Analysis(engine.identity, model, candidates, len(seen), edges)
