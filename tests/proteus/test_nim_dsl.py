"""Read scenario bytes and play only the program produced by the package."""
from dataclasses import replace
from pathlib import Path
import unittest

from graphs import assert_nim
from reader_fixture import reader_service
from petrell.loader import Language, Package
from petrell.mechanics import MechanicsError, Session
from petrell.proteus import Engine


MANIFEST = Path(__file__).resolve().parents[2] / "examples/proteus/nim/game.json"


class NimLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = Package.open(MANIFEST)
        cls.language = Language(cls.package, reader_service())
        cls.prepared = cls.language.prepare(cls.package.scenario)

    def test_graph(self):
        assert_nim(self, Engine(self.prepared))

    def test_checked_translation_of_configured_game(self):
        for route in ("TM", "TL"):
            with self.subTest(route=route):
                engine = Engine(self.prepared, route=route, limit=8_000_000)
                assert_nim(self, engine)
                self.play(Session.start(engine), "221")

    def play(self, session, moves):
        for actor, move in zip(("white", "black") * 3, moves):
            session.act(actor, move)
        self.assertIsNone(session.engine.turn(session.state))
        self.assertEqual(session.engine.observe(session.state, "white"), ["black", [], "white"])

    def test_change_only_the_scenario(self):
        original = self.package.scenario
        one = original.replace(b"take 2\n", b"")
        self.assertNotEqual(original, one)
        game = Engine(self.language.prepare(one))
        session = Session.start(game)
        before = session.state
        self.assertEqual(game.decisions(before, "white"), ("1",))
        with self.assertRaisesRegex(MechanicsError, "not offered"):
            session.act("white", "2")
        self.assertIs(session.state, before)
        # Bypass the host menu guard to check admission inside the T program too.
        self.assertEqual(game._call("advance", before, "white", "2"), game.core.L("reject"))
        self.play(session, "11111")
        restored = Engine(self.language.prepare(original))
        self.play(Session.start(restored), "221")

    def test_order_and_costs_come_from_data(self):
        raw = b"players black white\npile 4\ntake 3\ntake 1\n"
        game = Engine(self.language.prepare(raw))
        session = Session.start(game)
        self.assertEqual(game.decisions(session.state, "black"), ("3", "1"))
        session.act("black", "3")
        self.assertEqual(game.observe(session.state, "white"), ["white", ["t"], []])
        self.assertEqual(game.decisions(session.state, "white"), ("1",))

    def test_invalid_scenarios_never_replace_a_live_session(self):
        session = Session.start(Engine(self.prepared))
        session.act("white", "2")
        before = session.engine.snapshot(session.state)
        raw = self.package.scenario
        for data, reason in ((raw + b"take 1\n", "duplicate move"),
                             (raw.replace(b"black", b"white"), "duplicate player"),
                             (raw.replace(b"take 1\n", b""), "take 1 required")):
            with self.subTest(reason=reason), self.assertRaisesRegex(
                    MechanicsError, "translator rejected: " + reason):
                session = Session.start(Engine(self.language.prepare(data)))
            self.assertEqual(session.engine.snapshot(session.state), before)

        extra = b'module Extra; import Move from Game; Move |= Wait; Wait := "wait";'
        extended = replace(self.package, grammars=self.package.grammars + (extra,))
        language = Language(extended, reader_service())
        with self.assertRaisesRegex(MechanicsError, "translator rejected: unsupported move"):
            session = Session.start(Engine(language.prepare(raw + b"wait\n")))
        self.assertEqual(session.engine.snapshot(session.state), before)
        session.act("black", "2")
        session.act("white", "1")
        self.assertIsNone(session.engine.turn(session.state))
