"""Finite deterministic migration gate; not a general Proteus proof rule.

The checked translation preserves successful ground observations under its
contract. This additional gate compares the interactive reachable suffix
for the specified observer set, exact menus, and identical wire states.
"""
from collections import deque
from dataclasses import dataclass

from petrell.mechanics import MechanicsError, Inconclusive, digest, strings
from petrell.proteus import Engine, _decode, _encode


@dataclass(frozen=True)
class Handover:
    source: str
    target: str
    initial_state_digest: str
    states: int
    edges: int
    observers: tuple


def migrate(session, target, observers, *, max_states=10000, max_edges=100000):
    """Atomically switch a committed T session to a checked TM or TL artifact.

    The finite continuation graph must close within both budgets. No provider
    calls, nondeterministic effects, hidden host data, or cross-source
    correspondences are admitted by this experiment. All named observers are
    compared; the caller must supply the complete observation domain.
    """
    source, state = session.engine, session.state
    if not isinstance(source, Engine) or not isinstance(target, Engine):
        raise MechanicsError("handover requires two Proteus engines")
    if (source.language != "T" or source.route is not None
            or target.route not in ("TM", "TL")
            or target.source_identity != source.source_identity
            or source.capabilities or target.capabilities):
        raise MechanicsError("handover requires a pure same-source checked translation")
    observers = strings(observers, "observers")
    if not observers:
        raise MechanicsError("observer domain must be explicit and nonempty")
    if any(type(n) is not int or n <= 0 for n in (max_states, max_edges)):
        raise MechanicsError("handover budgets must be positive")

    initial = _decode(source.core, state)
    target_state = _encode(target.core, initial)
    # Use immutable native proper trees as exact keys, not just hashes.
    queue = deque([(state, target_state)])
    seen = {state}
    edges = 0

    def equal(a, b, label):
        if a != b:
            raise MechanicsError("handover mismatch: " + label)

    while queue:
        left, right = queue.popleft()
        equal(_decode(source.core, left), _decode(target.core, right), "state")
        actor = source.turn(left)
        equal(actor, target.turn(right), "turn")
        if actor is not None and actor not in observers:
            raise MechanicsError("observer domain omits active actor")
        for observer in observers:
            equal(source.observe(left, observer), target.observe(right, observer),
                  "observation")
            equal(source.decisions(left, observer), target.decisions(right, observer),
                  "menu")
        if actor is None:
            continue
        for move in source.decisions(left, actor):
            if edges == max_edges:
                raise Inconclusive("handover edge budget exhausted")
            edges += 1
            a, b = source.advance(left, actor, move), target.advance(right, actor, move)
            equal(_decode(source.core, a), _decode(target.core, b), "successor")
            if a not in seen:
                if len(seen) == max_states:
                    raise Inconclusive("handover state budget exhausted")
                seen.add(a)
                queue.append((a, b))

    record = Handover(source.identity, target.identity, digest(initial),
                      len(seen), edges, observers)
    # No externally visible change until every comparison succeeds.
    session.engine, session.state = target, target_state
    return record
