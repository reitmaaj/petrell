"""Proteus communication adapter for mechanics_network."""
from .mechanics import MechanicsError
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
