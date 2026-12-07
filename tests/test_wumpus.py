"""Regression tests for the original Wumpus rules, using Petrell itself."""
import unittest

from examples.wumpus import CAVE, PLAYER, action_map, load_game, play
from petrell import Atom


class WumpusTests(unittest.TestCase):
    def game(self, layout):
        game = load_game(layout=layout)
        game.world_phase(1000)
        return game

    def choose(self, game, key, select=lambda opts: opts[0]):
        option = action_map(game)[key]
        game.round(lambda p, state, opts: option, world_budget=1000,
                   select_world=select)
        self.assertFalse(game.options('world'))

    def shoot(self, game, path, select=lambda opts: opts[0]):
        self.choose(game, ('shoot',))
        for room in path:
            self.choose(game, ('aim', room))
        self.choose(game, ('shoot', *path, *([0] * (5-len(path)))), select)

    def end(self, game, reason):
        self.assertEqual(game.state('world')[Atom('result', (PLAYER, reason))], 1)
        self.assertEqual(game.state(PLAYER)[Atom('recv', ('world', 'end', reason))], 1)
        self.assertFalse(action_map(game))

    def view(self, game):
        view, = (a.args[2:] for a in game.state(PLAYER)
                 if a.name == 'recv' and a.args[:2] == ('world', 'view'))
        return view

    def test_map_and_seed(self):
        self.assertEqual(len(CAVE), 20)
        for room, exits in enumerate(CAVE, 1):
            self.assertEqual(len(set(exits)), 3)
            for other in exits:
                self.assertIn(room, CAVE[other-1])
        self.assertEqual(load_game(42).state('world'), load_game(42).state('world'))
        with self.assertRaises(ValueError):
            load_game(layout=(1, 1, 2, 3, 4, 5))

    def test_private_warnings_and_legal_moves(self):
        game = self.game((1, 2, 5, 8, 3, 4))
        self.assertEqual(self.view(game), (1, 2, 5, 8, 5, 1, 2, 0))
        self.assertEqual(set(action_map(game)), {
            ('move', 1), ('move', 2), ('move', 5), ('move', 8), ('shoot',),
        })
        self.assertFalse({'wumpus', 'pit_pair', 'bat_pair', 'terrain', 'near'}
                         & {a.name for a in game.state(PLAYER)})
        self.choose(game, ('move', 1))
        self.assertEqual(self.view(game), (1, 2, 5, 8, 5, 1, 2, 0))

    def test_direct_and_multihop_win(self):
        for target, path in ((2, (2,)), (3, (2, 3))):
            with self.subTest(path=path):
                game = self.game((1, target, 4, 5, 6, 7))
                self.shoot(game, path)
                self.end(game, 'won')

    def test_self_hit(self):
        game = self.game((1, 20, 3, 4, 5, 6))
        self.shoot(game, (2, 1))
        self.end(game, 'arrow')

    def test_deflection(self):
        game = self.game((1, 2, 3, 4, 5, 6))

        def select(opts):
            landings = {a.args[1]: t for t in opts for a in t.rhs
                        if a.name == 'landed'}
            if landings:
                self.assertEqual(set(landings), {2, 5, 8})
                return landings[2]
            return opts[0]

        self.shoot(game, (20,), select)
        self.end(game, 'won')

    def test_pit(self):
        game = self.game((1, 20, 2, 3, 4, 5))
        self.choose(game, ('move', 2))
        self.end(game, 'pit')

    def test_bats_chain_into_pit(self):
        game = self.game((1, 20, 3, 4, 2, 5))
        destinations = iter((5, 3))

        def select(opts):
            if len(opts) == 20:
                moves = {a.args[1]: t for t in opts for a in t.rhs
                         if a.name == 'at'}
                self.assertEqual(set(moves), set(range(1, 21)))
                return moves[next(destinations)]
            return opts[0]

        self.choose(game, ('move', 2), select)
        self.end(game, 'pit')
        self.assertEqual(game.state(PLAYER)[Atom('recv', ('world', 'event', 'bat'))], 2)

    def test_wumpus_bump(self):
        for dest in (2, 3):
            with self.subTest(dest=dest):
                game = self.game((1, 2, 5, 6, 7, 8))

                def select(opts):
                    moves = {a.args[0]: t for t in opts for a in t.rhs
                             if a.name == 'wumpus'}
                    if moves:
                        self.assertEqual(set(moves), {1, 2, 3, 10})
                        return moves[dest]
                    return opts[0]

                self.choose(game, ('move', 2), select)
                if dest == 2:
                    self.end(game, 'wumpus')
                else:
                    self.assertEqual(self.view(game)[0], 2)
                    self.assertEqual(game.state('world')[Atom('wumpus', (3,))], 1)

    def test_five_misses(self):
        game = self.game((1, 20, 3, 4, 5, 6))

        def select(opts):
            return next((t for t in opts if Atom('wumpus', (20,)) in t.rhs), opts[0])

        for n in range(5):
            self.shoot(game, (2,), select)
            if n < 4:
                self.assertEqual(self.view(game)[4], 4-n)
        self.end(game, 'empty')

    def test_draft_bounds_and_backtracking(self):
        game = self.game((1, 20, 3, 4, 5, 6))
        self.choose(game, ('shoot',))
        self.assertNotIn(('shoot',), action_map(game))
        for room in (2, 3):
            self.choose(game, ('aim', room))
        self.assertNotIn(('aim', 2), action_map(game))
        for room in (4, 5, 6):
            self.choose(game, ('aim', room))
        self.assertEqual(set(action_map(game)), {('shoot', 2, 3, 4, 5, 6)})

    def test_cli(self):
        game = load_game(layout=(1, 2, 3, 4, 5, 6))
        inputs = iter(('s', '1', '2'))
        output = []
        self.assertEqual(play(game, seed=0, read=lambda _: next(inputs),
                              write=output.append), 'won')
        self.assertTrue(any('You win' in line for line in output))
        self.assertFalse(game.options(PLAYER))


if __name__ == '__main__':
    unittest.main()
