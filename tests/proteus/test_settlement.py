"""Automatic batches, replay and round publication using small independent ports."""
import unittest

from petrell.mechanics import Inconclusive, MechanicsError
from petrell.mechanics_network import DEFER, Network, Outgoing, Port, play_round, settle


class Menu:
    """A choice consumes the menu. A message supplies a new one."""

    def __init__(self, name, menu):
        self.identity = self.actor = "actor-" + name
        self.initial = menu

    def initialize(self):
        return self.initial

    def turn(self, state):
        return self.actor if state else None

    def decisions(self, state, actor):
        return state if actor == self.actor else ()

    def observe(self, state, actor):
        return self.decisions(state, actor)

    def advance(self, state, actor, decision):
        return ()


def network(menus, edges, automatic):
    def port(name, menu):
        def emit(before, actor, decision, after):
            if (name, decision) in edges:
                target, payload = edges[name, decision]
                yield Outgoing(target, "offer", payload)

        def receive(state, inbox):
            if state or len(inbox) != 1:
                raise MechanicsError("cannot replace an outstanding offer")
            return tuple(inbox[0].payload)

        return Port(Menu(name, menu), version="test", emit=emit, receive=receive)

    channels = {(src, dst, "offer") for (src, _), (dst, _) in edges.items()}
    return Network({n: port(n, m) for n, m in menus.items()}, channels, automatic=automatic)


class SettlementTests(unittest.TestCase):
    def test_simultaneous_automatics_before_player_and_replay(self):
        menu = ("send", "quiet")
        net = network({"b": menu, "p": ("play",), "a": menu},
                      {("a", "send"): ("b", ("ack",)), ("b", "send"): ("a", ("ack",))},
                      ("b", "a"))
        start = net.initialize()
        with self.assertRaises(MechanicsError):
            play_round(net, start, self.fail, max_steps=2)
        with self.assertRaises(Inconclusive):
            settle(net, start, self.fail, max_steps=0)
        calls, records = [], []

        def resolve(name, options):
            self.assertEqual(options, menu)
            self.assertEqual(records, [])
            calls.append(name)
            return "send"

        with self.assertRaises(Inconclusive):
            settle(net, start, resolve, max_steps=1, records=records)
        self.assertEqual(records, [])
        self.assertEqual(calls, ["a", "b"])
        calls.clear()
        after = settle(net, start, resolve, max_steps=2, records=records)
        self.assertEqual(calls, ["a", "b"])
        self.assertEqual(records, [("a", menu, "send"), ("b", menu, "send")])
        self.assertEqual(net.eligible(after), ("p",))
        self.assertEqual(after.epoch, 2)
        self.assertIs(settle(net, after, max_steps=0), after)
        replay = iter(records)
        self.assertEqual(settle(net, start, lambda *_: next(replay)[2], max_steps=2), after)

    def test_round_cancellation_deferral_and_post_action_delivery(self):
        net = network({"p": ("ask",), "q": ("wait",), "w": ()},
                      {("p", "ask"): ("w", ("reply",)), ("w", "reply"): ("p", ("ack",))},
                      ("w",))
        start = net.initialize()
        for stop in (None, EOFError(), KeyboardInterrupt()):
            def choose(name, *_):
                if name == "p":
                    return "ask"
                if stop:
                    raise stop
                return None

            self.assertIs(play_round(net, start, choose, self.fail, max_steps=1), start)
        delay = play_round(net, start, lambda *_: DEFER, self.fail, max_steps=0)
        self.assertEqual(delay.states, start.states)
        self.assertEqual(delay.epoch, 1)
        order = []

        def choose_first(name, actor, view, menu):
            order.append(name)
            return menu[0]

        after = play_round(net, start, choose_first, self.fail, order=("q", "p"), max_steps=1)
        self.assertEqual(order, ["q", "p"])
        self.assertEqual(net.local(after, "p"), ("ack",))
        self.assertEqual(after.epoch, 2)

    def test_failed_automatic_work_never_publishes_staged_round_or_records(self):
        net = network({"p": ("ask",), "q": ("wait",), "w": ()},
                      {("p", "ask"): ("w", ("retry", "send")),
                       ("w", "retry"): ("w", ("retry", "send")),
                       ("w", "send"): ("q", ("unexpected",))}, ("w",))
        start = net.initialize()
        records = [("earlier", ("a", "b"), "b")]

        def choose(name, *_):
            return "ask" if name == "p" else DEFER

        cases = (
            (None, MechanicsError),
            (lambda *_: None, MechanicsError),
            (lambda *_: DEFER, MechanicsError),
            (lambda *_: "bad", MechanicsError),
            (lambda *_: "send", MechanicsError),  # q deferred and still has an offer.
            (lambda *_: "retry", Inconclusive),  # Each retry starts another batch.
        )
        for resolver, error in cases:
            with self.assertRaises(error) as failure:
                play_round(net, start, choose, resolver, max_steps=3, records=records)
            self.assertIs(type(failure.exception), error)
            self.assertEqual(start, net.initialize())
            self.assertEqual(records, [("earlier", ("a", "b"), "b")])

    def test_invalid_budget_rejected_before_collection(self):
        net = network({"p": ("act",)}, {}, ())
        for bad in (None, True, -1, 0.5):
            with self.assertRaises(MechanicsError):
                play_round(net, net.initialize(), self.fail, max_steps=bad)
        with self.assertRaises(MechanicsError):
            play_round(net, net.initialize(), self.fail, max_steps=1, records=())
