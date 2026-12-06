"""Integration tests for the Game compatibility scheduler and real REPL."""
from collections import Counter
from random import Random
import unittest

from petrell import Atom, Game, Transition, parse
from petrell.repl import run_repl


def first(player, state, options):
    return options[0]


def snapshot(game):
    return {n: game.state(n) for n in ('world',) + game.players}


def scripted(game, inputs, **kwargs):
    inputs = iter(inputs)
    prompts, output = [], []

    def read(prompt):
        prompts.append(prompt)
        item = next(inputs, EOFError())
        if isinstance(item, BaseException):
            raise item
        return item

    run_repl(game, read=read, write=output.append, **kwargs)
    return prompts, output


class GameSchedulerTests(unittest.TestCase):
    def test_initialization_and_world_quiescence(self):
        g = Game(parse('seed(). seed()->ready(),send("a","start").'),
                 {'a': parse('recv("world","start")->done().')})
        self.assertFalse(g.options('a'))
        with self.assertRaises(ValueError):
            g.round(first)
        self.assertEqual(g.world_phase(5), 1)
        self.assertEqual(g.round(first), 0)
        self.assertEqual(g.state('a'), Counter({Atom('done'): 1}))
        self.assertFalse(g.options('world'))
        self.assertFalse(g.options('a'))

    def test_budget_resume_matches_uninterrupted_world(self):
        source = 'a(). a()->b(),send("p","a"). b()->c(),send("p","b"). c()->done(),send("p","c"). view():-b().'
        partial = Game(parse(source), {'p': parse('')})
        complete = Game(parse(source), {'p': parse('')})
        old = partial.network.state('world')
        self.assertEqual(partial.world_phase(0), 0)
        self.assertEqual(partial.network.epoch, 0)
        self.assertEqual(partial.world_phase(1), 1)
        self.assertEqual(partial.derived('world'), {Atom('view')})
        self.assertEqual(partial.network.state('world'), old)
        self.assertFalse(partial.network.derived('world'))
        self.assertFalse(partial.state('p'))
        with self.assertRaises(ValueError):
            partial.round(first)
        with self.assertRaises(ValueError):
            partial.step('world', partial.options('world')[0])
        self.assertEqual(partial.world_phase(1), 1)
        self.assertFalse(partial.derived('world'))
        self.assertFalse(partial.state('p'))
        self.assertEqual(partial.world_phase(1), 1)
        self.assertEqual(complete.world_phase(10), 3)
        self.assertEqual(snapshot(partial), snapshot(complete))
        self.assertEqual(partial.network.epoch, 1)

    def test_exact_budget_completion_not_exhaustion(self):
        game = Game(parse('a(). a()->b().'), {})
        prompts, output = scripted(game, [], world_budget=1)
        self.assertFalse(prompts)
        self.assertEqual(output, ['No available actions.'])
        self.assertEqual(game.state('world'), Counter({Atom('b'): 1}))

    def test_world_failure_after_partial_phase_rolls_back(self):
        g = Game(parse('a(). a()->b(),send("p","ok"). b()->send("missing","bad").'), {'p': parse('')})
        old = snapshot(g)
        self.assertEqual(g.world_phase(1), 1)
        self.assertIn(Atom('b'), g.state('world'))
        with self.assertRaises(ValueError):
            g.world_phase(1)
        self.assertEqual(snapshot(g), old)
        self.assertEqual(g.network.epoch, 0)
        self.assertEqual(g.world_phase(1), 1)

    def test_world_failure_preserves_committed_brain_intentions(self):
        g = Game(parse('recv(P,"act")->send("missing","bad").'),
                 {'p': parse('ready(). ready()->send("world","act"),waiting().')})
        with self.assertRaises(ValueError):
            g.round(first)
        self.assertEqual(g.state('p'), Counter({Atom('waiting'): 1}))
        self.assertEqual(g.state('world'), Counter({Atom('recv', ('p', 'act')): 1}))
        self.assertEqual(g.network.epoch, 1)
        self.assertEqual(len(g.options('world')), 1)

    def test_brain_budget_and_early_commit(self):
        brain = parse('a(). a()->b(). b()->c(),send("world","act"). c()->d().')
        world = parse('recv(P,"act")->send(P,"ack").')
        for budget in (1, 2, 3, 10):
            g = Game(world, {'p': brain})
            g.round(first, brain_budget=budget)
            self.assertIn(Atom('b' if budget == 1 else 'c' if budget == 2 else 'd'), g.state('p'))
            self.assertEqual(g.state('p')[Atom('recv', ('world', 'ack'))], int(budget >= 2))
        g = Game(world, {'p': brain})
        calls = []

        def choose(player, state, options):
            calls.append(player)
            return options[0] if len(calls) == 1 else None

        g.round(choose, brain_budget=10)
        self.assertEqual(calls, ['p', 'p'])
        self.assertEqual(g.state('p'), Counter({Atom('b'): 1}))

    def test_multiple_local_requests_wait_for_barrier(self):
        brain = parse('go(). go()->next(),send("world","a"). next()->send("world","b"). '
                      'recv("world","ack",X)->seen(X).')
        g = Game(parse('recv(P,X)->send(P,"ack",X).'), {'p': brain})
        calls = []

        def choose(player, state, options):
            calls.append(state)
            self.assertFalse(g.state('world'))
            return options[0]

        g.round(choose, brain_budget=20)
        self.assertEqual(len(calls), 2)
        self.assertEqual(g.state('p'), Counter({Atom('recv', ('world', 'ack', 'a')): 1,
                                               Atom('recv', ('world', 'ack', 'b')): 1}))
        g.round(first, brain_budget=20)
        self.assertEqual(g.state('p'), Counter({Atom('seen', ('a',)): 1, Atom('seen', ('b',)): 1}))

    def test_aborted_brain_choices_leave_no_messages(self):
        g = Game(parse(''), {p: parse('go(). go()->send("world","act").') for p in ('b', 'a')})
        old = snapshot(g)

        def choose(player, state, options):
            if player == 'b':
                raise RuntimeError('abort')
            return options[0]

        with self.assertRaises(RuntimeError):
            g.round(choose)
        self.assertEqual(snapshot(g), old)
        self.assertEqual(g.network.epoch, 0)
        g.round(first)
        self.assertEqual(sum(g.state('world').values()), 2)

    def test_manual_step_requires_enabled_transition(self):
        g = Game(parse('a(). a()->b().'), {})
        t, = g.options('world')
        for forged in (Transition(3, (), (Atom('a'),)), Transition(0, t.lhs, (Atom('x'),))):
            with self.assertRaises(ValueError):
                g.step('world', forged)
        g.step('world', t)
        with self.assertRaises(ValueError):
            g.step('world', t)
        self.assertEqual(g.state('world'), Counter({Atom('b'): 1}))

    def test_invalid_budget_and_reserved_name(self):
        with self.assertRaises(ValueError):
            Game(parse(''), {'world': parse('')})
        g = Game(parse(''), {})
        for kwargs in ({'brain_budget': 0}, {'brain_budget': -2}, {'world_budget': -1}):
            with self.assertRaises(ValueError):
                g.round(first, **kwargs)
        with self.assertRaises(ValueError):
            g.world_phase(-1)
        self.assertEqual(g.network.epoch, 0)

    def test_canonical_player_order_and_seeded_replay(self):
        world = parse('coin(). recv(P,"take"),coin()->win(P). won(P):-win(P). '
                      'recv(P,"take"),won(Q)->lost(P).')
        brain = parse('go(). go()->send("world","take").')
        for seed in range(10):
            a = Game(world, dict.fromkeys(('b', 'a'), brain))
            b = Game(world, dict.fromkeys(('a', 'b'), brain))
            self.assertEqual(a.players, ('a', 'b'))
            a.round(first, select_world=Random(seed).choice)
            b.round(first, select_world=Random(seed).choice)
            self.assertEqual(snapshot(a), snapshot(b))
            self.assertEqual(sum(n for x, n in a.state('world').items() if x.name == 'win'), 1)
            self.assertEqual(sum(n for x, n in a.state('world').items() if x.name == 'lost'), 1)


class RealReplTests(unittest.TestCase):
    def test_invalid_inputs_and_numeric_limits(self):
        game = Game(parse(''), {'p': parse('go(). go()->done().')})
        invalid = ['', '-1', '+1', '1.0', '１', '²', 'x', '2', '9'*5000]
        prompts, output = scripted(game, invalid + [' 001 '])
        self.assertEqual(prompts, ['p> ']*(len(invalid)+1))
        self.assertEqual(sum(line.startswith('Enter ') for line in output), len(invalid))
        self.assertEqual(output[-1], 'No available actions.')
        self.assertEqual(game.state('p'), Counter({Atom('done'): 1}))

    def test_quit_aliases_and_interrupts(self):
        for ending in ('q', 'quit', ':quit', EOFError(), KeyboardInterrupt()):
            g = Game(parse(''), dict.fromkeys(('a', 'b'), parse('go(). go()->done().')))
            old = snapshot(g)
            prompts, _ = scripted(g, ['1', ending])
            self.assertEqual(prompts, ['a> ', 'b> '])
            self.assertEqual(snapshot(g), old)

    def test_passes_and_round_limit(self):
        g = Game(parse(''), {'p': parse('go(). go()->done().')})
        prompts, output = scripted(g, ['0', '0'], rounds=2)
        self.assertEqual(prompts, ['p> ', 'p> '])
        self.assertNotIn('No available actions.', output)
        self.assertEqual(g.state('p'), Counter({Atom('go'): 1}))
        self.assertEqual(g.network.epoch, 5)

    def test_zero_rounds_still_initializes(self):
        g = Game(parse('go(). go()->send("p","start").'), {'p': parse('recv("world","start")->done().')})
        prompts, output = scripted(g, [], rounds=0)
        self.assertFalse(prompts)
        self.assertFalse(output)
        self.assertEqual(len(g.options('p')), 1)

    def test_repl_budget_exhaustion_after_intention(self):
        g = Game(parse('recv(P,"act")->loop(). loop()->loop().'),
                 {'p': parse('go(). go()->send("world","act").')})
        prompts, output = scripted(g, ['1'], world_budget=3)
        self.assertEqual(prompts, ['p> '])
        self.assertEqual(output[-1], 'World transition budget exhausted; stopping.')
        self.assertIn(Atom('loop'), g.state('world'))
        self.assertIn(Atom('recv', ('p', 'act')), g.network.state('world'))

    def test_brain_budget_in_real_menu(self):
        g = Game(parse(''), {'a': parse('a(). a()->b(). b()->c(). c()->d().')})
        prompts, output = scripted(g, ['1', '1', '0', '1'], brain_budget=10)
        self.assertEqual(prompts, ['a> ']*4)
        self.assertIn('1. b() -> c().', output)
        self.assertEqual(g.state('a'), Counter({Atom('d'): 1}))

    def test_repl_rejects_bad_limits_before_initialization(self):
        for kwargs in ({'rounds': -1}, {'world_budget': 0}, {'brain_budget': 0}):
            g = Game(parse('->go().'), {})
            with self.assertRaises(ValueError):
                scripted(g, [], **kwargs)
            self.assertEqual(g.network.epoch, 0)
