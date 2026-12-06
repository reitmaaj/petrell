import random
import unittest
from pathlib import Path

from petrell import Atom, Game, format_document, parse


ROOT = Path(__file__).resolve().parents[1] / 'examples' / 'observatory'


def new_game():
    brain = parse((ROOT / 'brain.pmr').read_text(encoding='utf-8'))
    world = parse((ROOT / 'world.pmr').read_text(encoding='utf-8'))
    game = Game(world, {'alice': brain, 'bob': brain})
    game.world_phase(100)
    return game


def menu(game, player):
    return {a.args[2:]: t for t in game.options(player) for a in t.rhs
            if a.name == 'send' and a.args[:2] == ('world', 'act')}


def play(game, alice=None, bob=None, select=lambda opts: opts[0]):
    for player, action in [('alice', alice), ('bob', bob)]:
        if action is not None:
            game.step(player, menu(game, player)[action])
    game.world_phase(100, select)
    if game.options('world'):
        raise AssertionError('world did not quiesce')


class ObservatoryTests(unittest.TestCase):
    def test_roundtrip(self):
        for path in ROOT.glob('*.pmr'):
            canonical = format_document(parse(path.read_text(encoding='utf-8')))
            self.assertEqual(format_document(parse(canonical)), canonical)

    def test_cooperation_then_competition(self):
        for first in ('alice', 'bob'):
            with self.subTest(first=first):
                g = new_game()
                play(g, ('read', 'archive'), ('take', 'battery'))
                self.assertIn(Atom('known', ('alice', 'orion')), g.state('world'))
                self.assertFalse(any('orion' in a.args for a in g.state('bob')))
                play(g, ('move', 'courtyard'), ('move', 'courtyard'))
                play(g, ('move', 'workshop'), ('move', 'observatory'))
                play(g, ('take', 'lens'), ('install', 'battery'))
                play(g, ('move', 'courtyard'), ('move', 'vault'))
                self.assertIn(Atom('recv', ('world', 'view', 'observatory', 'empty', 'unknown', 'gate_locked')), g.state('bob'))
                play(g, ('move', 'observatory'))
                self.assertNotIn(('unlock', 'orion'), menu(g, 'bob'))
                play(g, ('unlock', 'orion'))
                self.assertIn(Atom('gate', ('locked',)), g.state('world'))
                play(g, ('install', 'lens'))
                play(g, ('unlock', 'orion'))
                self.assertIn(Atom('gate', ('open',)), g.state('world'))
                play(g, ('move', 'vault'), ('move', 'vault'))

                def prefer(opts):
                    return next((t for t in opts if Atom('recv', (first, 'act', 'claim', 'relic')) in t.lhs), opts[0])

                play(g, ('claim', 'relic'), ('claim', 'relic'), prefer)
                self.assertEqual(g.state('world')[Atom('winner', (first,))], 1)
                self.assertNotIn(Atom('relic'), g.state('world'))
                for player in g.players:
                    options = g.options(player)
                    self.assertEqual(len(options), 1)
                    g.step(player, options[0])
                    self.assertIn(Atom('game_over', (first,)), g.state(player))
                    self.assertFalse(g.options(player))

    def test_contention_and_return(self):
        g = new_game()
        play(g, ('move', 'courtyard'))
        play(g, ('move', 'generator'))
        play(g, ('take', 'battery'), ('take', 'battery'))
        self.assertIn(Atom('cargo', ('alice', 'battery')), g.state('world'))
        self.assertIn(Atom('recv', ('world', 'view', 'generator', 'empty', 'unknown', 'already_taken')), g.state('bob'))
        play(g, ('return', 'battery'))
        play(g, None, ('take', 'battery'))
        self.assertIn(Atom('cargo', ('bob', 'battery')), g.state('world'))
        self.assertIn(Atom('cargo', ('alice', 'empty')), g.state('world'))

    def test_random_play_invariants(self):
        for seed in range(8):
            rng = random.Random(seed)
            g = new_game()
            for _ in range(75):
                g.round(lambda p, s, opts: rng.choice(opts), select_world=rng.choice)
                state = g.state('world')
                self.assertFalse(g.options('world'))
                self.assertFalse(any(a.name in ('recv', 'report') for a in state))
                for player in g.players:
                    for pred in ('at', 'cargo', 'known'):
                        self.assertEqual(sum(n for a, n in state.items() if a.name == pred and a.args[0] == player), 1)
                    inbox = g.state(player)
                    self.assertEqual(sum(n for a, n in inbox.items() if a.name in ('recv', 'game_over')), 1)
                for item, site in [('lens', 'workshop'), ('battery', 'generator')]:
                    count = state[Atom('stock', (site, item, 'available'))] + state[Atom('socket', (item, 'filled'))]
                    count += sum(state[Atom('cargo', (p, item))] for p in g.players)
                    self.assertEqual(count, 1)
                if not any(g.options(p) for p in g.players):
                    break


if __name__ == '__main__':
    unittest.main()
