"""One definition, unrelated programs. Neither turn order nor victory is implicit."""
from pathlib import Path
import unittest

from petrell.loader import Language, Package, reader_service
from petrell.mechanics import Session
from petrell.proteus import Engine


HOLD = Path(__file__).resolve().parents[2] / "examples/proteus/hold/game.json"


class GameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hold = Package.open(HOLD)
        cls.language = Language(cls.hold, reader_service())

    def test_same_player_moves_again_or_loses_to_a_nonparticipant(self):
        game = Engine(self.language.prepare(self.hold.scenario))
        start = game.initialize()
        self.assertEqual(game.decisions(start, "red"), ("hold", "pass"))
        self.assertEqual(game.decisions(start, "blue"), ())
        self.assertEqual(game._call("advance", start, "blue", "pass"), game.core.L("reject"))
        ready = game.advance(start, "red", "hold")
        self.assertEqual(game.turn(ready), "red")
        self.assertEqual(game.decisions(ready, "red"), ("finish",))
        for state, choice, result, winner in (
                (start, "pass", "lost", "blue"), (ready, "finish", "won", "red")):
            after = game.advance(state, "red", choice)
            self.assertIsNone(game.turn(after))
            self.assertEqual(game.observe(after, "blue"), [[result], winner])
            self.assertEqual(game._call("advance", after, "red", choice), game.core.L("reject"))

    def test_numeric_actions_and_two_field_state(self):
        game = Engine(self.language.prepare(
            b"initial (open, 12)\n"
            b"(open, N) -- pilot:K --> (closed, N-K) where K in [14, 12, 3], K <= N\n"
            b"winner (closed, N) = crew\n"))
        start = game.initialize()
        self.assertEqual(game.decisions(start, "pilot"), ("12", "3"))
        self.assertEqual(game._call("advance", start, "pilot", "14"), game.core.L("reject"))
        for choice, count in (("12", 0), ("3", 9)):
            live = Session.start(game)
            live.act("pilot", choice)
            self.assertEqual(game.observe(live.state, "crew"), [["closed", ["t"] * count], "crew"])
