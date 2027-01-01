"""Bulk-synchronous composition of opaque mechanics states.

The host owns routing and atomic publication only. Each port owns local
semantics, disclosure and reception. All local decisions see the previous
barrier; deliveries cannot enable actions within the same barrier.
"""
from dataclasses import dataclass
import json
from types import MappingProxyType

from .mechanics import Inconclusive, MechanicsError, digest, strings

# Identity for a single activation. None instead cancels collection.
DEFER = object()


@dataclass(frozen=True)
class Outgoing:
    destination: str
    topic: str
    payload: object


@dataclass(frozen=True)
class Incoming:
    sender: str
    topic: str
    payload: object


@dataclass(frozen=True)
class Selection:
    actor: str
    decision: str


@dataclass(frozen=True)
class NetworkState:
    epoch: int
    states: tuple


def _copy(value):
    # Transport only. Do not retain mutable aliases into a sender's payload.
    try:
        return json.loads(json.dumps(value, allow_nan=False, sort_keys=True))
    except (ValueError, TypeError, RecursionError) as exc:
        raise MechanicsError("invalid message transport value") from exc


class Port:
    """Trusted application binding of a mechanics engine to two pure ports."""
    def __init__(self, engine, *, version, emit, receive):
        strings([version], "port version")
        if not callable(emit) or not callable(receive):
            raise MechanicsError("invalid port functions")
        self.engine = engine
        self.emit = emit
        self.receive = receive
        self.identity = digest([engine.identity, version])

    def step(self, state, selection):
        actor, decision = selection.actor, selection.decision
        if actor is None or self.engine.turn(state) != actor:
            raise MechanicsError("actor does not own component activation")
        if decision not in self.engine.decisions(state, actor):
            raise MechanicsError("decision was not offered by component")
        after = self.engine.advance(state, actor, decision)
        outgoing = tuple(self.emit(state, actor, decision, after))
        if any(not isinstance(message, Outgoing) for message in outgoing):
            raise MechanicsError("port returned malformed outgoing messages")
        return after, outgoing


class Network:
    def __init__(self, ports, channels, *, max_messages=10000, automatic=()):
        self.names = tuple(sorted(strings(tuple(ports), "component names")))
        if not self.names or any(not isinstance(p, Port) for p in ports.values()):
            raise MechanicsError("invalid component ports")
        self.ports = MappingProxyType(dict(ports))
        self.automatic = frozenset(strings(tuple(automatic), "automatic components"))
        if not self.automatic <= self.ports.keys():
            raise MechanicsError("unknown automatic component")
        routes = []
        for route in channels:
            sender, receiver, topic = route
            if sender not in ports or receiver not in ports:
                raise MechanicsError("channel references unknown component")
            strings([topic], "topic")
            routes.append((sender, receiver, topic))
        if len(set(routes)) != len(routes):
            raise MechanicsError("duplicate channel")
        self.channels = frozenset(routes)
        if type(max_messages) is not int or max_messages <= 0:
            raise MechanicsError("max_messages must be positive")
        self.max_messages = max_messages
        self.identity = digest([[name, ports[name].identity] for name in self.names]
                               + [sorted(self.channels), max_messages, sorted(self.automatic)])

    def initialize(self):
        return NetworkState(0, tuple(self.ports[n].engine.initialize() for n in self.names))

    def local(self, state, component):
        if component not in self.ports:
            raise MechanicsError("unknown component")
        return state.states[self.names.index(component)]

    def turn(self, state, component):
        return self.ports[component].engine.turn(self.local(state, component))

    def observe(self, state, component, actor):
        return self.ports[component].engine.observe(self.local(state, component), actor)

    def decisions(self, state, component, actor):
        return self.ports[component].engine.decisions(self.local(state, component), actor)

    def eligible(self, state):
        """Active automatic components run at a separate, earlier barrier."""
        ready = tuple(n for n in self.names if self.turn(state, n) is not None)
        return tuple(n for n in ready if n in self.automatic) or ready

    def collect(self, state, choose, *, order=None):
        """Give the selector only one local observation and menu at a time."""
        eligible = self.eligible(state)
        order = eligible if order is None else tuple(order)
        if len(order) != len(eligible) or set(order) != set(eligible):
            raise MechanicsError("collection order must cover eligible components exactly")
        if not eligible:
            return state
        selections = {}
        for name in order:
            actor = self.turn(state, name)
            menu = self.decisions(state, name, actor)
            if not menu:
                raise MechanicsError("active component without decisions")
            view = self.observe(state, name, actor)
            try:
                decision = choose(name, actor, view, menu)
            except (EOFError, KeyboardInterrupt):
                return state
            if decision is None:
                return state
            selections[name] = DEFER if decision is DEFER else Selection(actor, decision)
        return self.advance(state, selections)

    def advance(self, state, selections):
        """Apply a complete frozen batch and route messages in canonical order."""
        eligible = self.eligible(state)
        if not isinstance(selections, dict) or set(eligible) != selections.keys():
            raise MechanicsError("one selection or defer required per eligible component")
        if not eligible:
            raise MechanicsError("no eligible components")
        if any(s is not DEFER and not isinstance(s, Selection) for s in selections.values()):
            raise MechanicsError("invalid selection")
        if any(selections[n] is DEFER for n in self.automatic.intersection(eligible)):
            raise MechanicsError("automatic components cannot defer")
        staged = dict(zip(self.names, state.states))
        inboxes = {name: [] for name in self.names}
        count = 0
        for name in self.names:
            if name not in selections or selections[name] is DEFER:
                continue
            after, outgoing = self.ports[name].step(staged[name], selections[name])
            staged[name] = after
            for message in outgoing:
                if count >= self.max_messages:
                    raise Inconclusive("message budget exceeded")
                if not isinstance(message.destination, str) or not isinstance(message.topic, str):
                    raise MechanicsError("invalid message address")
                if (name, message.destination, message.topic) not in self.channels:
                    raise MechanicsError("unauthorized channel")
                inboxes[message.destination].append(
                    Incoming(name, message.topic, _copy(message.payload)))
                count += 1
        for name in self.names:
            if inboxes[name]:
                staged[name] = self.ports[name].receive(staged[name], tuple(inboxes[name]))
        return NetworkState(state.epoch + 1, tuple(staged[n] for n in self.names))

    def snapshot(self, state):
        return {"network": self.identity, "epoch": state.epoch,
                "components": {n: self.ports[n].engine.snapshot(self.local(state, n))
                               for n in self.names}}

    def restore(self, snapshot):
        if (not isinstance(snapshot, dict) or set(snapshot) != {"network", "epoch", "components"}
                or snapshot["network"] != self.identity
                or type(snapshot["epoch"]) is not int or snapshot["epoch"] < 0
                or not isinstance(snapshot["components"], dict)
                or set(snapshot["components"]) != set(self.names)):
            raise MechanicsError("invalid network snapshot")
        states = tuple(self.ports[n].engine.restore(snapshot["components"][n])
                       for n in self.names)
        return NetworkState(snapshot["epoch"], states)


@dataclass
class Session:
    network: Network
    state: NetworkState

    @classmethod
    def start(cls, network):
        return cls(network, network.initialize())

    def act(self, selections):
        self.state = self.network.advance(self.state, selections)

    def collect(self, choose, *, order=None):
        after = self.network.collect(self.state, choose, order=order)
        committed = after is not self.state
        self.state = after
        return committed
