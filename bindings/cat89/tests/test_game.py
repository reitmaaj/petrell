import unittest
from cat89 import search_game, has_openspiel


def solve(pile, provider="native", **options):
    return search_game(initial=(pile, 0), root=(pile, 0),
        player=lambda s: s[1] if s[0] else None,
        actions=lambda s: tuple(range(min(s[0], 2))),
        child=lambda s, a: (s[0] - a - 1, 1 - s[1]),
        returns=lambda s: (-1, 1) if s[1] == 0 else (1, -1),
        evaluate=lambda s: (0, 0), player_count=2, action_count=2,
        max_length=12, provider=provider, **options)


class GameSearchTests(unittest.TestCase):
    def test_native(self):
        for pile in range(1, 13):
            r = solve(pile, depth=12)
            self.assertTrue(r.exact)
            self.assertEqual(r.value, 1 if pile % 3 else -1)
            if pile % 3:
                self.assertEqual(r.action + 1, pile % 3)

    @unittest.skipUnless(has_openspiel(), "optional provider")
    def test_openspiel(self):
        for pile in range(1, 13):
            self.assertEqual(solve(pile, "openspiel", depth=12).value,
                             solve(pile, depth=12).value)
        result = solve(1, "mcts", depth=0, simulations=32, seed=7)
        self.assertEqual(result.action, 0)
        self.assertLessEqual(result.simulations, 32)

    def test_callback_failure(self):
        def fail(state, action):
            raise LookupError("original callback failure")
        with self.assertRaisesRegex(LookupError, "original callback failure"):
            search_game(initial=0, root=0, player=lambda s: 0,
                        actions=lambda s: (0,), child=fail,
                        returns=lambda s: (0, 0), evaluate=lambda s: (0, 0),
                        player_count=2, action_count=1, max_length=2)
