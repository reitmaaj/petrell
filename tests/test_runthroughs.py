import random
import unittest
from pathlib import Path

from petrell import Atom, Game, parse
from petrell.repl import run_repl


ROOT = Path(__file__).resolve().parents[1] / 'examples' / 'observatory'


class RunthroughTests(unittest.TestCase):
    def replay(self, name, seed, winner):
        brain = parse((ROOT / 'brain.pmr').read_text(encoding='utf-8'))
        world = parse((ROOT / 'world.pmr').read_text(encoding='utf-8'))
        game = Game(world, {'alice': brain, 'bob': brain})
        commands = iter((ROOT / 'runthroughs' / (name + '.txt')).read_text().splitlines())
        output = []

        def read(prompt):
            choice = next(commands, None)
            self.assertIsNotNone(choice, 'script ended before game quiescence')
            output.append(prompt + choice)
            return choice

        run_repl(game, read=read, write=output.append,
                 select_world=random.Random(seed).choice)
        self.assertIsNone(next(commands, None), 'unused scripted input')
        self.assertEqual(output[-1], 'No available actions.')
        self.assertFalse(any(line.startswith('Enter ') for line in output))
        self.assertEqual(game.state('world')[Atom('winner', (winner,))], 1)
        self.assertNotIn(Atom('relic'), game.state('world'))
        for player in game.players:
            self.assertEqual(game.state(player)[Atom('game_over', (winner,))], 1)
            self.assertFalse(game.options(player))
        self.assertFalse(game.options('world'))
        return '\n'.join(output)

    def test_cooperative(self):
        self.replay('cooperative', 0, 'alice')

    def test_competitive(self):
        output = self.replay('competitive', 4, 'bob')
        for result in ('already_taken', 'gate_locked', 'missing_lens', 'returned'):
            self.assertIn('"' + result + '"', output)

    def test_same_choices_alternate_winner(self):
        self.replay('cooperative', 1, 'bob')


if __name__ == '__main__':
    unittest.main()
