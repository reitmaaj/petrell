"""Compare private player turns and settled rounds with the frozen PMR graph."""
from itertools import product
import json
import unittest

from graphs import fixture
from petrell.mechanics_network import DEFER, Selection
from petrell.treasure import build, play_round, start


PLAYERS = ("alice", "bob")


class TreasureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = build()
        cls.offer = start(cls.net)

    def restore(self, state):
        saved = json.loads(json.dumps(self.net.snapshot(state)))
        restored = self.net.restore(saved)
        self.assertEqual(restored, state)
        return restored

    def test_world_barriers(self):
        net = self.net
        initial = net.initialize()
        self.assertEqual(net.eligible(initial), ("world",))
        self.assertEqual(net.decisions(initial, "world", "world"), ("announce",))
        self.assertEqual(net.advance(initial, {"world": Selection("world", "announce")}),
                         self.offer)
        pending = net.advance(self.offer, {p: Selection(p, "take") for p in PLAYERS})
        self.assertEqual(net.eligible(pending), ("world",))
        self.assertEqual(net.observe(pending, "world", "world"), [])
        self.assertEqual(net.decisions(pending, "world", "world"), PLAYERS)
        for p in PLAYERS:
            self.assertEqual(net.observe(pending, p, p), ["waiting", []])
            self.assertEqual(net.decisions(pending, p, p), ())
        after = net.advance(self.restore(pending), {"world": Selection("world", "bob")})
        self.assertEqual(net.eligible(after), PLAYERS)
        self.assertEqual(net.decisions(after, "alice", "alice"), ("ack_loss",))
        self.assertEqual(net.decisions(after, "bob", "bob"), ("ack_win",))

    def test_hidden_claim_cannot_change_the_other_offer(self):
        net = self.net
        for viewer, other in (PLAYERS, PLAYERS[::-1]):
            def choose(name, actor, view, menu):
                return DEFER if name == viewer else "take"

            claimed = play_round(net, self.offer, choose, self.fail)
            self.assertEqual(net.observe(claimed, "world", "world"), other)
            for state in (self.offer, claimed):
                self.assertEqual(net.observe(state, viewer, viewer), ["ready", "treasure"])
                self.assertEqual(net.decisions(state, viewer, viewer), ("take", "decline"))
                for hidden in (other, "world"):
                    self.assertEqual(net.observe(state, hidden, viewer), [])
                    self.assertEqual(net.decisions(state, hidden, viewer), ())

    def check_position(self, state, row):
        net = self.net
        self.assertIsNone(net.turn(state, "world"))
        self.assertEqual(net.observe(state, "world", "world"), row["owner"] or [])
        choices = []
        for p in PLAYERS:
            expected = row["players"][p]
            self.assertEqual(net.observe(state, p, p),
                             [expected["state"], expected["message"] or []])
            menu = list(net.decisions(state, p, p))
            self.assertEqual(net.turn(state, p), p if menu else None)
            self.assertNotIn("defer", menu)
            options = menu + ["defer"] if menu else []
            self.assertEqual(options, expected["choices"])
            choices.append(options or [None])
        active = tuple(p for p in PLAYERS if row["players"][p]["choices"])
        self.assertEqual(net.eligible(state), active)
        expected_edges = [(a, b, tie) for a, b in product(*choices) if a or b
                          for tie in (PLAYERS if a == b == "take" else (None,))]
        self.assertCountEqual(expected_edges,
                              [(e["choices"]["alice"], e["choices"]["bob"], e["tie"])
                               for e in row["edges"]])
        return active

    def submit(self, state, row, edge, order):
        seen, ties = [], []

        def choose(name, actor, view, menu):
            seen.append(name)
            expected = row["players"][name]
            self.assertEqual(actor, name)
            self.assertEqual(view, [expected["state"], expected["message"] or []])
            self.assertEqual(list(menu) + ["defer"], expected["choices"])
            move = edge["choices"][name]
            return DEFER if move == "defer" else move

        def resolve(menu):
            self.assertEqual(tuple(seen), order)
            self.assertEqual(menu, PLAYERS)
            self.assertIn(edge["tie"], menu)
            ties.append(edge["tie"])
            return edge["tie"]

        after = play_round(self.net, state, choose, resolve, order=order)
        self.assertEqual(tuple(seen), order)
        self.assertEqual(ties, [edge["tie"]] if edge["tie"] else [])
        self.assertGreater(after.epoch, state.epoch)
        return after

    def test_checked_round_graphs(self):
        for route in ("TM", "TL"):
            with self.subTest(route=route):
                self.net = build(route=route)
                self.offer = start(self.net)
                self.check_round_graph()

    def test_round_graph(self):
        self.check_round_graph()

    def check_round_graph(self):
        graph = fixture("treasure")
        rows = {r["id"]: r for r in graph["states"]}
        first = graph["initial"]
        states = {first: self.offer}
        paths = {first: []}
        pending = [first]
        edges = loops = terminals = 0
        for key in pending:
            row, state = rows[key], states[key]
            restored = self.restore(state)
            active = self.check_position(state, row)
            if not active:
                terminals += 1
                continue
            for edge in row["edges"]:
                edges += 1
                path = paths[key] + [(edge["choices"], edge["tie"])]
                with self.subTest(prefix=path):
                    after = self.submit(state, row, edge, active)
                    reverse = self.submit(restored, row, edge, active[::-1])
                    self.assertEqual(after, reverse)
                    target = edge["to"]
                    if target not in states:
                        states[target] = after
                        paths[target] = path
                        pending.append(target)
                    # The epoch changes on every round, including all-defer loops.
                    self.assertEqual(after.states, states[target].states)
            loop, = (e for e in row["edges"] if e["to"] == key)
            loops += 1
            delayed = state
            for _ in range(3):
                delayed = self.submit(delayed, row, loop, active)
                self.assertEqual(delayed.states, state.states)
            suffix = next(e for e in row["edges"] if e["to"] != key)
            result = self.submit(self.restore(delayed), row, suffix, active)
            self.assertEqual(result.states, states[suffix["to"]].states)

        self.assertEqual(states.keys(), rows.keys())
        self.assertEqual(len({s.states for s in states.values()}), 20)
        self.assertEqual((edges, loops, terminals), (54, 15, 5))
