import unittest
from petrell.repl import run_repl


class StubGame:
    players = ('alice', 'bob')

    def __init__(self):
        self.menus = {'alice': ('a1', 'a2'), 'bob': ('b1',), 'world': ()}
        self.applied = []
        self.phases = 0

    def options(self, component):
        return self.menus[component]

    def world_phase(self, budget, select):
        self.phases += 1
        return 0

    def round(self, select_player, world_budget, select_world, *, brain_budget=1):
        staged = []
        for player in self.players:
            options = self.options(player)
            if options:
                choice = select_player(player, {}, options)
                if choice is not None:
                    staged.append((player, choice))
        for player, choice in staged:
            self.applied.append((player, choice))
            self.menus[player] = ()
        return self.world_phase(world_budget, select_world)


class ReplTests(unittest.TestCase):
    def run_script(self, game, commands, **kwargs):
        prompts, output = [], []
        commands = iter(commands)

        def read(prompt):
            prompts.append(prompt)
            try:
                return next(commands)
            except StopIteration:
                raise EOFError from None

        run_repl(game, read=read, write=output.append, **kwargs)
        return prompts, output

    def test_round_robin_and_invalid_input(self):
        g = StubGame()
        prompts, output = self.run_script(g, ['9', ' 2 ', '1'])
        self.assertEqual(prompts, ['alice> ', 'alice> ', 'bob> '])
        self.assertEqual(g.applied, [('alice', 'a2'), ('bob', 'b1')])
        self.assertIn('2. a2', output)
        self.assertIn('1. b1', output)
        self.assertEqual(output[-1], 'No available actions.')
        self.assertEqual(g.phases, 2)

    def test_pass_and_quit(self):
        g = StubGame()
        prompts, _ = self.run_script(g, ['0', 'q'])
        self.assertEqual(prompts, ['alice> ', 'bob> '])
        self.assertEqual(g.applied, [])
        self.assertEqual(g.phases, 1)

    def test_eof_stops_immediately(self):
        g = StubGame()
        prompts, _ = self.run_script(g, ['1'])
        self.assertEqual(prompts, ['alice> ', 'bob> '])
        self.assertEqual(g.applied, [])
        self.assertEqual(g.phases, 1)

    def test_skip_empty_brain(self):
        g = StubGame()
        g.menus['alice'] = ()
        prompts, _ = self.run_script(g, ['1'])
        self.assertEqual(prompts, ['bob> '])

    def test_round_limit(self):
        g = StubGame()
        prompts, _ = self.run_script(g, ['0', '0'], rounds=1)
        self.assertEqual(prompts, ['alice> ', 'bob> '])
        self.assertEqual(g.phases, 2)

    def test_world_budget(self):
        g = StubGame()
        g.menus['world'] = ('loop',)
        g.world_phase = lambda budget, select: budget
        prompts, output = self.run_script(g, [])
        self.assertFalse(prompts)
        self.assertIn('World transition budget exhausted; stopping.', output)
