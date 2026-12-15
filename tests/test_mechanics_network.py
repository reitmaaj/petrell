import importlib.util
import json
import unittest

from petrell.mechanics import MechanicsError
from petrell.mechanics_network import Network, Port, Outgoing, Selection, Session


class Node:
    def __init__(self, identity):
        self.identity = identity
    def initialize(self): return ()
    def turn(self, state): return self.identity
    def observe(self, state, actor): return list(state)
    def decisions(self, state, actor):
        return ("send",) if actor == self.identity else ()
    def advance(self, state, actor, decision): return state + ("acted",)
    def snapshot(self, state): return list(state)
    def restore(self, snapshot): return tuple(snapshot)


def node(name, destination, *, reject=False):
    def emit(before, actor, decision, after):
        return (Outgoing(destination, "topic", list(before)),)
    def receive(state, inbox):
        if reject:
            raise MechanicsError("reception failed")
        return state + tuple((m.sender, tuple(m.payload)) for m in inbox)
    return Port(Node(name), version="test-v1", emit=emit, receive=receive)


class NetworkTests(unittest.TestCase):
    def test_barrier_and_identity(self):
        n = Network({"a": node("a", "b"), "b": node("b", "a")},
                    [("a", "b", "topic"), ("b", "a", "topic")])
        s = Session.start(n)
        old = s.state
        s.act({"b": Selection("b", "send"), "a": Selection("a", "send")})
        self.assertEqual(n.local(s.state, "a"), ("acted", ("b", ())))
        self.assertEqual(n.local(s.state, "b"), ("acted", ("a", ())))
        self.assertEqual(n.local(old, "a"), ())
        self.assertEqual(s.state.epoch, 1)
        # Use the simple test nodes with no nested message values for JSON restoration.
        self.assertEqual(n.restore(json.loads(json.dumps(n.snapshot(old)))), old)
        self.assertEqual(n.advance(old, {"a": Selection("a", "send"),
                                         "b": Selection("b", "send")}), s.state)

    def test_atomic_rejection(self):
        for channels, reject in [([], False), ([("a", "b", "topic")], True)]:
            n = Network({"a": node("a", "b"), "b": node("b", "a", reject=reject)}, channels)
            s = Session.start(n)
            before = s.state
            with self.assertRaises(MechanicsError):
                s.act({"a": Selection("a", "send")})
            self.assertEqual(s.state, before)
            with self.assertRaises(MechanicsError):
                s.act({"a": Selection("b", "send")})
            self.assertEqual(s.state, before)


HAS_BOTH = (importlib.util.find_spec("rosetta_parser") is not None
            and importlib.util.find_spec("proteus_bootstrap") is not None)


@unittest.skipUnless(HAS_BOTH, "optional Proteus and Rosetta checkouts")
class HeterogeneousTests(unittest.TestCase):
    def test_native_roundtrip_and_barrier(self):
        from examples.heterogeneous.investigation.run import build
        n = build()
        s = Session.start(n)
        before = s.state
        self.assertEqual(n.decisions(before, "archive", "archivist"), ())
        with self.assertRaises(MechanicsError):
            s.act({"scout": Selection("scout", "send"),
                   "archive": Selection("archivist", "report")})
        self.assertEqual(s.state, before)
        s.act({"scout": Selection("scout", "send")})
        self.assertEqual(n.observe(s.state, "scout", "scout"), "waiting")
        self.assertIn("Identity", n.observe(s.state, "archive", "archivist")["reconstructible"])
        self.assertEqual(n.restore(json.loads(json.dumps(n.snapshot(s.state)))), s.state)
        s.act({"archive": Selection("archivist", "report")})
        self.assertEqual(n.observe(s.state, "scout", "scout"), "solved")
        self.assertIsNone(n.turn(s.state, "archive"))


if __name__ == "__main__":
    unittest.main()
