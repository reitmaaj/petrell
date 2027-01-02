"""Simultaneous decisions between two real, separately configured T controllers."""
import json
import unittest

from petrell.mechanics import Inconclusive, MechanicsError
from petrell.mechanics_network import DEFER, Network, Selection, Session
from petrell.mechanics_ports import proteus_port
from petrell.proteus import Engine, prepare_controller


# Configuration: actor, destination, private value, initial state, reception policy.
PEER = """
artifact game : T {
  entry(q) :=
    if fst(snd(q)) = "init" then fourth(fst(q))
    else if fst(snd(q)) = "turn" then
      if second(snd(q)) = "idle" then [] else fst(fst(q))
    else if fst(snd(q)) = "observe" then
      if third(snd(q)) = fst(fst(q)) then [second(snd(q)), third(fst(q))] else []
    else if fst(snd(q)) = "decisions" then
      if second(snd(q)) = "ready" then ["send", "quiet"] else ["read"]
    else if fst(snd(q)) = "advance" then ["ok", "idle"]
    else if fst(snd(q)) = "emit" then
      if fourth(snd(q)) = "send" then [[second(fst(q)), "note", third(fst(q))]] else []
    else if fst(snd(q)) = "receive" then
      if fourth(snd(fst(q))) = "reject" then ["reject"]
      else ["ok", [second(snd(q)), third(snd(q))]]
    else ["reject"];
  def second(x) := fst(snd(x));
  def third(x) := second(snd(x));
  def fourth(x) := third(snd(x))
}
"""
CHANNELS = (("a", "b", "note"), ("b", "a", "note"))
SEND = {"a": Selection("alice", "send"), "b": Selection("bob", "send")}


def network(*, channels=CHANNELS, limit=2, policy="accept", start="ready", secret="red",
            automatic=()):
    def peer(*config):
        return proteus_port(Engine(prepare_controller(PEER, config)))

    return Network({"a": peer("alice", "b", secret, "ready", "accept"),
                    "b": peer("bob", "a", "blue", start, policy)},
                   channels, max_messages=limit, automatic=automatic)


class DeliveryTests(unittest.TestCase):
    def test_collection_order_and_reciprocal_delivery(self):
        net = network()
        results = []
        for order in (("a", "b"), ("b", "a")):
            session = Session.start(net)
            before = session.state
            views = {}

            def choose(name, actor, observation, menu):
                self.assertIs(session.state, before)
                views[name] = (actor, observation, tuple(menu))
                return "send"

            self.assertTrue(session.collect(choose, order=order))
            self.assertEqual(tuple(views), order)
            self.assertEqual(views, {"a": ("alice", ["ready", "red"], ("send", "quiet")),
                                     "b": ("bob", ["ready", "blue"], ("send", "quiet"))})
            after = session.state
            self.assertEqual(after.epoch, before.epoch + 1)
            self.assertEqual(net.observe(after, "a", "alice"), [["idle", [["b", "note", "blue"]]], "red"])
            self.assertEqual(net.observe(after, "b", "bob"), [["idle", [["a", "note", "red"]]], "blue"])
            self.assertEqual(net.decisions(after, "b", "bob"), ("read",))
            self.assertEqual(net.restore(json.loads(json.dumps(net.snapshot(after)))), after)
            results.append(after)
        self.assertEqual(*results)

    def test_frozen_peer_view_and_cancel_after_first_choice(self):
        seen = []
        for secret, first in (("red", "send"), ("green", "quiet")):
            session = Session.start(network(secret=secret))
            before = session.state

            def choose(name, actor, observation, menu):
                if name == "a":
                    return first
                seen.append((actor, observation, tuple(menu)))
                return None

            self.assertFalse(session.collect(choose, order=("a", "b")))
            self.assertIs(session.state, before)
        self.assertEqual(seen, [("bob", ["ready", "blue"], ("send", "quiet"))] * 2)

        for stop in (EOFError, KeyboardInterrupt):
            def interrupt(name, *_):
                if name == "a":
                    return "send"
                raise stop

            self.assertFalse(session.collect(interrupt, order=("a", "b")))
            self.assertIs(session.state, before)

    def test_deferral_is_explicit_and_messages_wait_for_the_next_turn(self):
        session = Session.start(network())
        before = session.state
        for invalid in ({"a": SEND["a"]}, {"a": SEND["a"], "b": Selection("bob", "read")},
                        {"a": SEND["a"], "b": Selection("alice", "quiet")}):
            with self.assertRaises(MechanicsError):
                session.act(invalid)
            self.assertIs(session.state, before)
        for order in (("a",), ("a", "a"), ("a", "b", "a")):
            with self.assertRaises(MechanicsError):
                session.collect(lambda *_: "send", order=order)
            self.assertIs(session.state, before)
        self.assertTrue(session.collect(lambda name, *_: "send" if name == "a" else DEFER))
        self.assertEqual(session.network.observe(session.state, "b", "bob"),
                         [["ready", [["a", "note", "red"]]], "blue"])
        session.act({"b": Selection("bob", "read")})
        self.assertIsNone(session.network.turn(session.state, "b"))

    def test_inactive_receiver_can_become_active(self):
        session = Session.start(network(start="idle"))
        self.assertIsNone(session.network.turn(session.state, "b"))
        session.act({"a": SEND["a"]})
        self.assertEqual(session.network.decisions(session.state, "b", "bob"), ("read",))

    def test_automatic_components_run_first_and_cannot_defer(self):
        net = network(automatic=("b",))
        session = Session.start(net)
        before = session.state
        self.assertEqual(net.eligible(before), ("b",))
        with self.assertRaises(MechanicsError):
            session.act(SEND)
        with self.assertRaises(MechanicsError):
            session.collect(lambda *_: DEFER)
        self.assertIs(session.state, before)
        self.assertTrue(session.collect(lambda *_: "send", order=("b",)))
        self.assertEqual(net.eligible(session.state), ("a",))
        self.assertEqual(net.decisions(session.state, "a", "alice"), ("read",))
        with self.assertRaises(MechanicsError):
            network().restore(net.snapshot(session.state))
        session.act({"a": Selection("alice", "read")})
        self.assertEqual(net.eligible(session.state), ())
        self.assertFalse(session.collect(lambda *_: self.fail("unexpected prompt")))

    def test_publication_is_atomic_on_routing_reception_and_budget_errors(self):
        for options, error in (({"channels": CHANNELS[:1]}, MechanicsError),
                               ({"policy": "reject"}, MechanicsError),
                               ({"limit": 1}, Inconclusive)):
            session = Session.start(network(**options))
            before = session.state
            with self.subTest(options=options), self.assertRaises(error) as failure:
                session.act(SEND)
            self.assertIs(type(failure.exception), error)
            self.assertIs(session.state, before)
