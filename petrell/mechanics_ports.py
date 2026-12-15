"""Native engine-specific communication adapters for mechanics_network."""
from .mechanics import MechanicsError, digest, strings
from .mechanics_network import Outgoing, Port


def proteus_port(engine):
    """Native operations emit(pre-state, actor, decision, post-state),
    receive(state, [[sender, topic, payload], ...]) -> [ok, state].
    No implicit export of state and no Python rules for message interpretation.
    """
    from .proteus import _decode

    def emit(before, actor, decision, after):
        result = engine._call("emit", before, actor, decision,
                              _decode(engine.core, after))
        messages = _decode(engine.core, result)
        if not isinstance(messages, list):
            raise MechanicsError("native emit must return a list")
        for message in messages:
            if not isinstance(message, list) or len(message) != 3:
                raise MechanicsError("invalid native message")
            yield Outgoing(*message)

    def receive(state, inbox):
        result = engine._call("receive", state,
                              [[m.sender, m.topic, m.payload] for m in inbox])
        try:
            parts = tuple(engine.core.items(result))
        except ValueError as exc:
            raise MechanicsError("invalid native reception result") from exc
        if len(parts) != 2 or parts[0] != "ok":
            raise MechanicsError("native reception rejected")
        after = parts[1]
        engine.turn(after)
        return after

    return Port(engine, version="proteus-message-v1", emit=emit, receive=receive)


def rosetta_port(engine, *, sends, receives):
    """Bind the single-observer acquisition engine to explicit information ports.

    Outgoing grants must follow from the sender's committed local result.
    Incoming grants must match a declared sender/topic/grouping contract.
    An allowed incoming message supplies actual information availability,
    not a new equivalence premise. The host declares trustworthy sources.
    """
    from .rosetta import Engine
    if not isinstance(engine, Engine):
        raise MechanicsError("initial Rosetta port requires the acquisition engine")
    outgoing, incoming = {}, {}
    for rule in sends:
        decision = rule["decision"]
        if decision not in engine.actions:
            raise MechanicsError("unknown sending decision")
        destination, topic = rule["destination"], rule["topic"]
        strings([destination], "destination")
        strings([topic], "topic")
        grant = engine._group(rule["group"])
        if not grant:
            raise MechanicsError("empty outgoing information")
        outgoing.setdefault(decision, []).append((destination, topic, grant))
    for rule in receives:
        sender, topic = rule["sender"], rule["topic"]
        strings([sender], "sender")
        strings([topic], "topic")
        grant = engine._group(rule["group"])
        if not grant or (sender, topic) in incoming:
            raise MechanicsError("invalid or duplicate reception contract")
        incoming[sender, topic] = grant

    def emit(before, actor, decision, after):
        for destination, topic, grant in outgoing.get(decision, ()):
            if not engine.diagram.reconstructs(after, grant):
                raise MechanicsError("sender cannot reconstruct transmitted information")
            yield Outgoing(destination, topic, sorted(grant))

    def receive(state, inbox):
        acquired = set(state)
        for message in inbox:
            grant = incoming.get((message.sender, message.topic))
            if grant is None or engine._group(message.payload) != grant:
                raise MechanicsError("message violates Rosetta reception contract")
            acquired.update(grant)
        return frozenset(acquired)

    return Port(engine, version="rosetta-message-v1:" + digest([sends, receives]),
                emit=emit, receive=receive)
