import unittest
from random import Random

from examples.melee.__main__ import ROOT, PLAYERS, load_game
from examples.melee.build import world_source, brain_source
from petrell import Atom, format_document, parse
from petrell.repl import run_repl


def bodies(game):
    state = game.state('world')
    result = {}
    for atom, count in state.items():
        if atom.name == 'body':
            player, klass, location, hp, charge = atom.args
            if count != 1 or player in result or klass != player:
                raise AssertionError('duplicate or invalid character body')
            result[player] = (location, hp, charge)
    return result


def action(options, act, target):
    return next(t for t in options if any(a.name == 'send' and a.args[3:] == (act, target) for a in t.rhs))


class MeleeTests(unittest.TestCase):
    def test_documents_and_generator(self):
        for name, source in [('world', world_source()), ('brain', brain_source())]:
            self.assertEqual((ROOT / (name + '.pmr')).read_text(encoding='utf-8'), source)
            canonical = format_document(parse(source))
            self.assertEqual(format_document(parse(canonical)), canonical)

    def replay(self, seed):
        game = load_game()
        commands = iter((ROOT / 'runthrough.txt').read_text(encoding='utf-8').splitlines())
        used = []
        snapshots = {}
        abilities = set()
        output = []

        def read(prompt):
            player = prompt[:-2]
            self.assertIn(player, PLAYERS)
            choice = next(commands, None)
            self.assertIsNotNone(choice, 'premature end of input')
            used.append(choice)
            options = game.options(player)
            transition = options[int(choice) - 1]
            for atom in transition.rhs:
                if atom.name == 'send':
                    round_number, act, target = atom.args[2:]
                    abilities.add((player, act))
                    snapshots.setdefault(round_number, bodies(game))
            return choice

        run_repl(game, read=read, write=output.append, select_world=Random(seed).choice)
        self.assertIsNone(next(commands, None), 'unused replay commands')
        self.assertEqual(len(used), 104)
        self.assertEqual(output[-1], 'No available actions.')
        self.assertFalse(any(line.startswith('Enter ') for line in output))
        self.assertEqual(game.state('world')[Atom('winner', ('fighter',))], 1)
        self.assertNotIn(Atom('flag'), game.state('world'))
        self.assertNotIn(Atom('draw'), game.state('world'))
        self.assertFalse(game.options('world'))
        for p in PLAYERS:
            self.assertEqual(game.state(p)[Atom('game_over', ('fighter',))], 1)
            self.assertFalse(game.options(p))
        self.assertEqual(bodies(game)['fighter'], ('tower', 1, 0))
        self.assertTrue(all(hp == 0 for p, (_, hp, _) in bodies(game).items() if p != 'fighter'))
        self.assertEqual(snapshots[2]['rogue'], ('tower', 4, 1))
        self.assertEqual(snapshots[2]['fighter'], ('courtyard', 3, 2))
        self.assertEqual(snapshots[3]['monk'], ('tower', 3, 1))
        self.assertEqual(snapshots[4]['rogue'][1], 0)
        self.assertEqual(snapshots[4]['barbarian'][1], 1)  # rogue's lethal-round strike landed
        self.assertEqual(snapshots[4]['monk'][1], 5)
        self.assertEqual(snapshots[5]['barbarian'][1], 0)  # healing cannot revive
        self.assertEqual(snapshots[5]['paladin'][1], 4)  # damage then self-healing
        self.assertEqual(snapshots[9]['fighter'][1], 4)
        for p, act in zip(PLAYERS, ('rage', 'heal', 'second_wind', 'dash', 'smite', 'shoot', 'sneak', 'firebolt')):
            self.assertIn((p, act), abilities)
        return snapshots, bodies(game)

    def test_replay_two_arbitration_seeds(self):
        self.assertEqual(self.replay(0), self.replay(11))

    def test_wait_draw_and_snapshot_barrier(self):
        game = load_game()
        game.world_phase(100)
        original = bodies(game)
        for rnd in range(1, 17):
            def choose(player, state, opts):
                self.assertEqual(bodies(game), original)
                self.assertIn(Atom('recv', ('world', 'turn', rnd, player, player, *original[player])), state)
                return action(opts, 'wait', 'self')
            game.round(choose)
            self.assertFalse(game.options('world'))
        self.assertEqual(game.state('world')[Atom('draw')], 1)
        self.assertEqual(bodies(game), original)
        self.assertFalse(any(a.name == 'winner' for a in game.state('world')))
        game.round(lambda p, s, opts: opts[0])
        for p in PLAYERS:
            self.assertIn(Atom('game_over', ('draw',)), game.state(p))
            self.assertFalse(game.options(p))


if __name__ == '__main__':
    unittest.main()
