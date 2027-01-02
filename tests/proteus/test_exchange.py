"""Exhaustive hidden-bit exchange with no referee or automatic work."""
from itertools import permutations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from petrell.loader import load_network
from petrell.mechanics import Inconclusive, MechanicsError
from petrell.mechanics_network import DEFER, Incoming, Network, Session, play_round


GAME = Path(__file__).resolve().parents[2] / "examples/proteus/exchange/game.json"
BITS = ("zero", "one")


class ExchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = load_network(GAME)

    def check_position(self, net, state, bits):
        active = tuple(n for n, bit in zip(net.names, bits) if bit is None)
        self.assertEqual(net.eligible(state), active)
        for n, mine, theirs in zip(net.names, bits, reversed(bits)):
            self.assertEqual(net.turn(state, n), n if mine is None else None)
            self.assertEqual(net.decisions(state, n, n), BITS if mine is None else ())
            expected = ["open"] if mine is None else [mine, theirs or []]
            self.assertEqual(net.observe(state, n, n), expected)
            for other in (*net.names, "unknown"):
                if n != other:
                    self.assertEqual(net.observe(state, n, other), [])
                    self.assertEqual(net.decisions(state, n, other), ())
        return active

    def submit(self, net, state, moves, order):
        prompts = []

        def choose(name, actor, view, menu):
            prompts.append((name, actor, view, menu))
            return moves[name]

        after = play_round(net, state, choose, self.fail, order=order, max_steps=0)
        self.assertEqual(prompts, [(n, n, ["open"], BITS) for n in order])
        self.assertEqual(after.epoch, state.epoch + 1)
        return after

    def check_graph(self, net):
        self.assertEqual(net.names, ("a", "b"))
        self.assertFalse(net.automatic)
        self.assertEqual(net.channels, {("a", "b", "bit"), ("b", "a", "bit")})
        # Index solely by submitted bits. An early commitment can reach
        # the other peer before its choice, without changing its prompt.
        pending = [(None, None)]
        states = {pending[0]: net.initialize()}
        edges = loops = terminals = 0
        for bits in pending:
            state = states[bits]
            restored = net.restore(json.loads(json.dumps(net.snapshot(state))))
            self.assertEqual(restored, state)
            active = self.check_position(net, restored, bits)
            if not active:
                terminals += 1
                continue
            for choices in product((*BITS, DEFER), repeat=len(active)):
                moves = dict(zip(active, choices))
                target = tuple(old if moves.get(n, DEFER) is DEFER else moves[n]
                               for n, old in zip(net.names, bits))
                for order in permutations(active):
                    after = self.submit(net, restored, moves, order)
                    if target not in states:
                        states[target] = after
                        pending.append(target)
                    self.assertEqual(after.states, states[target].states, (bits, moves, order))
                edges += 1
                loops += target == bits
        self.assertEqual(len({s.states for s in states.values()}), 9)
        self.assertEqual((len(states), edges, loops, terminals), (9, 21, 5, 4))

    def test_graph_on_all_routes(self):
        for route in (None, "TM", "TL"):
            with self.subTest(route=route):
                self.check_graph(self.net if route is None else load_network(GAME, route=route))

    def test_cancel_and_message_exhaustion_preserve_uncommitted_choices(self):
        limited = Network(self.net.ports, self.net.channels, max_messages=1)
        session = Session.start(limited)
        start = session.state
        self.assertFalse(session.collect(lambda n, *_: "one" if n == "a" else None))
        self.assertIs(session.state, start)
        with self.assertRaises(Inconclusive):
            session.collect(lambda *_: "zero")
        self.assertIs(session.state, start)
        self.assertTrue(session.collect(lambda n, *_: "one" if n == "a" else DEFER))
        self.check_position(limited, session.state, ("one", None))
        self.assertTrue(session.collect(lambda *_: "zero"))
        self.check_position(limited, session.state, ("one", "zero"))

    def test_controller_rechecks_staged_state_and_whole_inbox(self):
        port = self.net.ports["a"]
        engine = port.engine
        before = engine.initialize()
        _, _, payload = engine._position(before)
        after = engine.advance(before, "a", "one")
        # Bypass the host's normal menu and state checks.
        with self.assertRaises(MechanicsError):
            engine._with_position("advance-position", after, payload, "a", "zero")
        with self.assertRaises(MechanicsError):
            tuple(port.emit(before, "a", "one", before))
        incoming = Incoming("b", "bit", "zero")
        with self.assertRaises(MechanicsError):
            port.receive(after, (incoming, incoming))
        received = port.receive(after, (incoming,))
        self.assertEqual(engine.observe(received, "a"), ["one", "zero"])

    def test_missing_reception_rejects_entire_batch_after_first_delivery(self):
        # Leave both choices available but only accept zero in an inbox.
        source = GAME.with_name("game.rules").read_text(encoding="utf-8")
        variant = "".join(line.replace("B ∈ [zero, one]", "B ∈ [zero]") if "←" in line else line
                          for line in source.splitlines(keepends=True))
        self.assertNotEqual(source, variant)
        with TemporaryDirectory() as tmp:
            manifest = Path(tmp) / GAME.name
            manifest.write_bytes(GAME.read_bytes())
            manifest.with_name("game.rules").write_text(variant, encoding="utf-8")
            net = load_network(manifest)
        session = Session.start(net)
        start = session.state
        with self.assertRaisesRegex(MechanicsError, "reception rejected"):
            session.collect(lambda n, *_: "one" if n == "a" else "zero")
        self.assertIs(session.state, start)
        self.check_position(net, start, (None, None))
        self.assertTrue(session.collect(lambda *_: "zero"))
        self.check_position(net, session.state, ("zero", "zero"))
