"""Network invariants, adversarial policies and independent mailbox simulation."""
from collections import Counter
from itertools import product
from random import Random
import unittest

from petrell import Atom, Component, Game, Network, Policy, Transition, parallel_policy, parse


def states(net):
    return {n: net.state(n) for n in net.names}


def fail(*args):
    raise RuntimeError('selector failure')


class ConfigurationTests(unittest.TestCase):
    def test_empty_network_and_identity_barrier(self):
        net = Network({})
        self.assertEqual(net.names, ())
        self.assertEqual(net.channels, frozenset())
        self.assertEqual(net.superstep(), {})
        self.assertEqual(net.epoch, 1)
        self.assertEqual(states(net), {})

    def test_component_names_and_channels(self):
        docs = {'β': parse(''), 'a': parse(''), 'world': parse('')}
        net = Network(docs)
        self.assertEqual(net.names, ('a', 'world', 'β'))
        self.assertEqual(net.channels, frozenset(product(net.names, repeat=2)))
        self.assertEqual(Network(docs, []).channels, frozenset())
        for names in ({'': parse('')}, {1: parse('')}, {None: parse('')}):
            with self.assertRaises(ValueError):
                Network(names)
        for edges in ({('a', 'missing')}, {('missing', 'a')}, {('a',)}, {'ab'}, {('a', 'β', 'world')}):
            with self.subTest(edges=edges), self.assertRaises(ValueError):
                Network(docs, edges)

    def test_reserved_message_heads_all_arities(self):
        for source in ('send().', 'send("b","x").', 'send(X):-p(X).', 'recv():-p().', 'recv(X,Y,Z):-p(X,Y,Z).'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                Network({'a': parse(source)})

    def test_policy_validation(self):
        for select, budget in ((None, 1), ('first', 1), (lambda *a: None, -1), (lambda *a: None, 1.5)):
            with self.assertRaises(ValueError):
                Policy(select, budget)
        self.assertEqual(Policy(budget=0).budget, 0)
        self.assertEqual(parallel_policy(12).budget, 12)

    def test_unknown_component_and_override(self):
        net = Network({'a': parse('a().')})
        with self.assertRaises(ValueError):
            net.begin(('missing',))
        with self.assertRaises(ValueError):
            net.superstep((), policies={'a': Policy()})
        for op in (net.state, net.options, net.derived):
            with self.assertRaises(KeyError):
                op('missing')
        self.assertEqual(net.epoch, 0)
        self.assertEqual(net.superstep(), {'a': 0})


class TransactionTests(unittest.TestCase):
    def test_invalid_messages_abort_prior_good_sends(self):
        invalid = ('send()', 'send("b")', 'send(1,"x")', 'send("b",7)', 'send("missing","x")', 'send("a","x")')
        for bad in invalid:
            with self.subTest(bad=bad):
                net = Network({'a': parse('go(). go()->send("b","good"), ' + bad + '.'),
                               'b': parse('')}, {('a', 'b')})
                old = states(net)
                with self.assertRaises(ValueError):
                    net.superstep()
                self.assertEqual(states(net), old)
                self.assertEqual(net.epoch, 0)
                self.assertEqual(len(net.options('a')), 1)
                self.assertEqual(net.superstep(('b',)), {'b': 0})

    def test_invalid_selection_rollback(self):
        for bad in (Transition(99, (), (Atom('forged'),)), 5, 'invalid', [None], [Transition(0, (), ())]):
            with self.subTest(bad=bad):
                net = Network({'a': parse('go(). go()->send("b","x").'), 'b': parse('go(). go()->done().')})
                old = states(net)
                with self.assertRaises((ValueError, TypeError)):
                    net.superstep(policies={'b': Policy(lambda *args: bad)})
                self.assertEqual(states(net), old)
                self.assertEqual(net.epoch, 0)
                net.superstep()
                self.assertIn(Atom('done'), net.state('b'))

    def test_second_wave_failure_discards_first_wave(self):
        net = Network({'a': parse('start(). start()->mid(),send("b","first"). mid()->end(),send("bad","second").'),
                       'b': parse('')})
        old = states(net)
        with self.assertRaises(ValueError):
            net.superstep(policies={'a': Policy(budget=2)})
        self.assertEqual(states(net), old)
        self.assertEqual(net.epoch, 0)
        net.superstep(policies={'a': Policy(budget=1)})
        self.assertIn(Atom('mid'), net.state('a'))
        self.assertIn(Atom('recv', ('a', 'first')), net.state('b'))

    def test_selector_exceptions_including_interrupt(self):
        for error in (RuntimeError, KeyboardInterrupt, SystemExit, EOFError):
            net = Network({'a': parse('go(). go()->send("b","x").'), 'b': parse('go(). go()->done().')})
            old = states(net)

            def choose(*args):
                raise error('injected')

            with self.subTest(error=error), self.assertRaises(error):
                net.superstep(policies={'b': Policy(choose)})
            self.assertEqual(states(net), old)
            self.assertEqual(net.epoch, 0)
            net.superstep()
            self.assertEqual(net.epoch, 1)

    def test_generator_selection_fails_mid_iteration(self):
        net = Network({'a': parse('a(). b(). a()->x(). b()->y().')})
        old = states(net)

        def choose(name, state, options):
            yield options[0]
            raise RuntimeError('generator failed')

        with self.assertRaises(RuntimeError):
            net.superstep(policies={'a': Policy(choose)})
        self.assertEqual(states(net), old)
        self.assertEqual(net.epoch, 0)

    def test_stale_transition_after_resource_consumed(self):
        net = Network({'a': parse('coin(). coin()->done().')})
        old, = net.options('a')
        net.superstep()
        self.assertFalse(net.options('a'))
        # A stale transition returned for a different enabled menu must fail.
        net = Network({'a': parse('coin(). coin()->done(). done()->finished().')})
        net.superstep()
        before = states(net)
        with self.assertRaises(ValueError):
            net.superstep(policies={'a': Policy(lambda *args: old)})
        self.assertEqual(states(net), before)
        self.assertEqual(net.epoch, 1)

    def test_duplicate_batch_instances_are_resource_checked(self):
        for multiplicity in (1, 2, 3):
            net = Network({'a': parse('coin().' * multiplicity + 'coin()->send("b","coin").'), 'b': parse('')})
            before = states(net)
            policy = Policy(lambda name, state, options: [options[0], options[0]])
            if multiplicity == 1:
                with self.assertRaises(ValueError):
                    net.superstep(policies={'a': policy})
                self.assertEqual(states(net), before)
            else:
                net.superstep(policies={'a': policy})
                self.assertEqual(net.state('a')[Atom('coin')], multiplicity-2)
                self.assertEqual(net.state('b')[Atom('recv', ('a', 'coin'))], 2)

    def test_budget_zero_and_empty_selection(self):
        for policy in (Policy(fail, 0), Policy(lambda *args: None, 10), Policy(lambda *args: (), 10)):
            net = Network({'a': Component(parse('go(). go()->done().'), policy)})
            self.assertEqual(net.superstep(), {'a': 0})
            self.assertEqual(net.state('a'), Counter({Atom('go'): 1}))
            self.assertEqual(net.epoch, 1)

    def test_state_copy_and_old_snapshot_isolation(self):
        net = Network({'a': parse('go(). go()->send("b","x").'), 'b': parse('old(). seen():-old().')})
        before = net.state('b')
        before.clear()
        self.assertEqual(net.derived('b'), {Atom('seen')})
        phase = net.begin(('a', 'b'))
        copy = phase.state('b')
        copy[Atom('forged')] += 1
        phase.advance('a')
        self.assertEqual(phase.state('b'), Counter({Atom('old'): 1}))
        phase.commit()
        self.assertEqual(net.state('b'), Counter({Atom('old'): 1, Atom('recv', ('a', 'x')): 1}))
        self.assertEqual(before, Counter())

    def test_phase_lifetime_and_inactive_access(self):
        net = Network({'a': parse('go(). go()->done().'), 'b': parse('')})
        phase = net.begin(('a', 'a'))
        self.assertEqual(phase.active, ('a',))
        with self.assertRaises(ValueError):
            net.begin()
        for method in (phase.state, phase.options, phase.derived, phase.advance):
            with self.assertRaises(KeyError):
                method('b')
        phase.commit()
        for method, args in ((phase.state, ('a',)), (phase.options, ('a',)), (phase.derived, ('a',)),
                             (phase.advance, ('a',)), (phase.commit, ()), (phase.abort, ())):
            with self.assertRaises(ValueError):
                method(*args)
        self.assertEqual(net.state('a'), Counter({Atom('go'): 1}))

    def test_reentrant_phase_operations_are_rejected(self):
        net = Network({'a': parse('go(). go()->done().')})
        phase = net.begin()

        def choose(name, state, options):
            for method, args in ((phase.commit, ()), (phase.abort, ()), (phase.advance, ('a',)),
                                 (phase.state, ('a',)), (phase.options, ('a',)), (net.superstep, ())):
                with self.assertRaises(ValueError):
                    method(*args)
            return options[0]

        self.assertEqual(phase.advance('a', Policy(choose)), 1)
        phase.commit()
        self.assertEqual(net.state('a'), Counter({Atom('done'): 1}))

    def test_manually_managed_partial_phase_can_abort(self):
        net = Network({'a': parse('go(). go()->mid(). mid()->send("bad","x").')})
        phase = net.begin()
        with self.assertRaises(ValueError):
            phase.advance('a', Policy(budget=2))
        self.assertEqual(phase.state('a'), Counter({Atom('mid'): 1}))
        self.assertEqual(net.state('a'), Counter({Atom('go'): 1}))
        phase.abort()
        self.assertEqual(net.epoch, 0)


class MailboxModelTests(unittest.TestCase):
    def test_random_ring_barriers_against_independent_model(self):
        rng = Random(507)
        for size in (1, 2, 3, 5, 9):
            names = tuple(f'n{i}' for i in range(size))
            docs, model = {}, {}
            for i, n in enumerate(names):
                prev, nxt = names[(i-1) % size], names[(i+1) % size]
                parcels = [rng.randrange(4) for _ in range(9)]
                text = ''.join(f'parcel({p}).' for p in parcels)
                text += f'parcel(X)->send("{nxt}","item",X). recv("{prev}","item",X)->send("{nxt}","item",X).'
                docs[n] = Component(parse(text), parallel_policy())
                model[n] = Counter(Atom('parcel', (p,)) for p in parcels)
            net = Network(docs, {(n, names[(i+1) % size]) for i, n in enumerate(names)})
            total = size*9
            for epoch in range(36):
                active = rng.sample(list(names), rng.randrange(size+1))
                budgets = {n: rng.randrange(4) for n in active}
                outgoing = {n: Counter() for n in names}
                expected_waves = {}
                for n in active:
                    nxt = names[(names.index(n)+1) % size]
                    waves = 0
                    for _ in range(budgets[n]):
                        items = list(model[n])
                        if not items:
                            break
                        for a in items:
                            model[n][a] -= 1
                            if not model[n][a]:
                                del model[n][a]
                            outgoing[nxt][Atom('recv', (n, 'item', a.args[-1]))] += 1
                        waves += 1
                    expected_waves[n] = waves
                for n in names:
                    model[n].update(outgoing[n])
                with self.subTest(size=size, epoch=epoch):
                    counts = net.superstep(active, policies={n: parallel_policy(budgets[n]) for n in active})
                    self.assertEqual(counts, expected_waves)
                    self.assertEqual(states(net), model)
                    self.assertEqual(sum(sum(s.values()) for s in model.values()), total)
                    self.assertEqual(net.epoch, epoch+1)

    def test_fan_in_fan_out_and_topic_payload_distinctions(self):
        net = Network({'a': parse('go(). go()->send("c","topic",1),send("c","topic","1"),send("b","topic",1).'),
                       'b': parse('go(). go()->send("c","topic",1),send("c","other",1).'), 'c': parse('')})
        net.superstep()
        self.assertEqual(net.state('c'), Counter(Atom('recv', x) for x in (
            ('a', 'topic', 1), ('a', 'topic', '1'), ('b', 'topic', 1), ('b', 'other', 1))))
        self.assertEqual(net.state('b'), Counter({Atom('recv', ('a', 'topic', 1)): 1}))

    def test_explicit_phases_all_execution_permutations(self):
        from itertools import permutations
        docs = {n: parse('go(). go()->send("' + target + '","x").')
                for n, target in zip('abc', 'bca')}
        expected = None
        for order in permutations(docs):
            net = Network(docs)
            phase = net.begin()
            for n in order:
                phase.advance(n)
            phase.commit()
            result = states(net)
            if expected is None:
                expected = result
            self.assertEqual(result, expected)
