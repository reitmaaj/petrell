import unittest
from examples.categorical.chess.generate import build
from petrell.categorical.game import Game
from petrell.categorical.adversarial import Adversarial


class DeclarativeChessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = Game.compile(build())
        cls.ai = Adversarial(cls.game, depth=1)
        cls.initial = cls.game.initial_state()

    def test_initial_perft(self):
        for depth, expected in ((1, 20), (2, 400)):
            count, _ = self.ai.program.perft(self.initial.values, 0, depth)
            self.assertEqual(count, expected)

    def test_initial_search(self):
        # Search entirely in C, then confirm the root against the original
        # interpreter and a committed move with the same state.
        game = self.game
        state = self.initial
        menu = game.decisions(state, "white")
        self.assertEqual(len(menu), 20)
        command, result = self.ai.choose(state, menu)
        self.assertIn(command, menu)
        self.assertIsNotNone(result.value)
        after, _ = game.execute(state, command)
        self.assertEqual(game.current_controller(after), "black")
