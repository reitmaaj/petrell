"""The rule file alone controls who acts, which edges exist and who wins."""
from pathlib import Path
import unittest

from graphs import assert_nim
from petrell.loader import Language, Package, reader_service
from petrell.mechanics import MechanicsError, Session
from petrell.proteus import Engine


MANIFEST = Path(__file__).resolve().parents[2] / "examples/proteus/nim/rules.json"


class NimRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        package = Package.open(MANIFEST)
        cls.language = Language(package, reader_service())
        cls.raw = package.scenario
        cls.prepared = cls.language.prepare(cls.raw)

    def edit(self, *changes):
        raw = self.raw
        for old, new in changes:
            self.assertEqual(raw.count(old), 1)
            raw = raw.replace(old, new)
        return Engine(self.language.prepare(raw))

    def test_graph_on_all_routes(self):
        for route in (None, "TM", "TL"):
            with self.subTest(route=route):
                game = Engine(self.prepared, route=route, limit=8_000_000 if route else 1_000_000)
                assert_nim(self, game)

    def test_sources_control_guards_and_order(self):
        for edit in ((b"[1, 2]", b"[1]"), (b"K <= N", b"K <= N, K <= 1")):
            with self.subTest(edit=edit):
                game = self.edit(edit)
                live = Session.start(game)
                before = live.state
                self.assertEqual(game.decisions(before, "white"), ("1",))
                with self.assertRaisesRegex(MechanicsError, "not offered"):
                    live.act("white", "2")
                self.assertIs(live.state, before)
                self.assertEqual(game._call("advance", before, "white", "2"), game.core.L("reject"))
                for actor in ("white", "black", "white", "black", "white"):
                    live.act(actor, "1")
                self.assertEqual(game.observe(live.state, "white"), ["black", [], "white"])

        game = self.edit((b"white, black, 5", b"black, white, 4"), (b"[1, 2]", b"[3, 1]"))
        live = Session.start(game)
        self.assertEqual(game.decisions(live.state, "black"), ("3", "1"))
        live.act("black", "3")
        self.assertEqual(game.decisions(live.state, "white"), ("1",))

    def test_replacing_the_pile_bound_creates_an_invalid_terminal(self):
        # K <= 1 alone would still offer a move with no tokens left.
        game = self.edit((b"K <= N", b"K <= 1"))
        live = Session.start(game)
        for actor in ("white", "black", "white", "black"):
            live.act(actor, "1")
        before = live.state
        with self.assertRaisesRegex(MechanicsError, "winner with enabled decisions"):
            live.act("white", "1")
        self.assertIs(live.state, before)

    def test_successor_controls_turn_order(self):
        game = self.edit((b"(Q, P, N-K)", b"(P, Q, N-K)"))
        live = Session.start(game)
        for choice in "221":
            self.assertEqual(game.turn(live.state), "white")
            live.act("white", choice)
        self.assertIsNone(game.turn(live.state))

    def test_misere_changes_only_terminal_outcomes(self):
        normal = Engine(self.prepared)
        misere = self.edit((b"= Q\n", b"= P\n"))
        with self.assertRaisesRegex(MechanicsError, "another engine"):
            misere.restore(normal.snapshot(normal.initialize()))
        self.assertEqual(normal.initialize(), misere.initialize())
        pending = [normal.initialize()]
        terminals = edges = 0
        for state in pending:
            actor = normal.turn(state)
            self.assertEqual(misere.turn(state), actor)
            for player in ("white", "black"):
                expected = normal.observe(state, player)
                if actor is None:
                    self.assertNotEqual(expected[0], expected[2])
                    expected[2] = expected[0]
                self.assertEqual(misere.observe(state, player), expected)
                self.assertEqual(misere.decisions(state, player), normal.decisions(state, player))
            if actor is None:
                terminals += 1
                continue
            for choice in normal.decisions(state, actor):
                after = normal.advance(state, actor, choice)
                self.assertEqual(misere.advance(state, actor, choice), after)
                edges += 1
                if after not in pending:
                    pending.append(after)
        self.assertEqual((len(pending), edges, terminals), (10, 14, 2))

    def test_bad_program_cannot_replace_live_session(self):
        live = Session.start(Engine(self.prepared))
        live.act("white", "2")
        before = live.engine.snapshot(live.state)
        for old, new, error in ((b"[1, 2]", b"[1, 1]", "duplicate generator value"),
                                (b"N-K", b"N-X", "unbound variable"),
                                (b"K <= N", b"K <= 9", "subtraction underflow")):
            with self.subTest(new=new), self.assertRaisesRegex(MechanicsError, error):
                candidate = Session.start(self.edit((old, new)))
                if new == b"K <= 9":
                    candidate.act("white", "2")
                    candidate.act("black", "2")
                live = candidate
            self.assertEqual(live.engine.snapshot(live.state), before)
        live.act("black", "2")
        live.act("white", "1")
        self.assertEqual(live.engine.observe(live.state, "black"), ["black", [], "white"])
