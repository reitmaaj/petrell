import unittest
from collections import Counter
from pathlib import Path
from petrell import Atom, Component, Network, Policy, parallel_policy, parse


class NetworkTests(unittest.TestCase):
    def test_multihop_and_local_closure(self):
        root = Path(__file__).resolve().parents[1] / 'examples' / 'network'
        net = Network({n: Component(parse((root / (n + '.pmr')).read_text()), parallel_policy())
                       for n in ('source', 'relay', 'sink')},
                      {('source', 'relay'), ('relay', 'sink')})
        net.superstep()
        self.assertIn(Atom('received', ('lens',)), net.derived('relay'))
        self.assertFalse(net.state('sink'))
        self.assertFalse(net.derived('source'))
        net.superstep()
        self.assertEqual(net.state('sink'), Counter({Atom('recv', ('relay', 'parcel', 'lens')): 1}))
        self.assertNotIn(Atom('stored', ('lens',)), net.state('sink'))
        net.superstep()
        net.superstep()
        self.assertEqual(net.state('sink'), Counter({Atom('stored', ('lens',)): 2}))
        self.assertFalse(net.state('source'))
        self.assertFalse(net.state('relay'))
        self.assertFalse(net.derived('relay'))
        self.assertEqual(net.epoch, 4)

    def test_multiplicity_and_inactive_recipient(self):
        net = Network({'a': parse('go(). go() -> send("b","x"), send("b","x").'),
                       'b': parse('recv("a","x"), recv("a","x") -> both().')})
        self.assertEqual(net.superstep(('a',)), {'a': 1})
        self.assertEqual(net.state('b'), Counter({Atom('recv', ('a', 'x')): 2}))
        net.superstep(('b',))
        self.assertEqual(net.state('b'), Counter({Atom('both'): 1}))

    def test_self_message_cannot_be_consumed_until_barrier(self):
        net = Network({'a': Component(parse('go(). go() -> send("a","x"). '
                                            'recv("a","x") -> done().'), Policy(budget=10))})
        self.assertEqual(net.superstep(), {'a': 1})
        self.assertEqual(net.state('a'), Counter({Atom('recv', ('a', 'x')): 1}))
        self.assertEqual(net.superstep(), {'a': 1})
        self.assertEqual(net.state('a'), Counter({Atom('done'): 1}))

    def test_bidirectional_and_frozen_snapshot(self):
        docs = {'a': parse('go(). go() -> send("b","x"), local(). '
                           'recv("b","y") -> got().'),
                'b': parse('go(). go() -> send("a","y"), local(). '
                           'recv("a","x") -> got().')}
        net = Network(docs)
        seen = []

        def select(name, state, opts):
            seen.append(name)
            self.assertEqual(net.state('a'), Counter({Atom('go'): 1}))
            self.assertEqual(net.state('b'), Counter({Atom('go'): 1}))
            state.clear()  # selector receives a copy
            return opts[0]

        net.superstep(('b', 'a'), policies={n: Policy(select, 5) for n in docs})
        self.assertEqual(seen, ['a', 'b'])
        for name in docs:
            self.assertIn(Atom('local'), net.state(name))
            self.assertNotIn(Atom('got'), net.state(name))
        net.superstep()
        self.assertTrue(all(Atom('got') in net.state(n) for n in docs))

    def test_invalid_route_aborts_every_component(self):
        net = Network({'a': parse('go(). go() -> send("b","x").'),
                       'b': parse('go(). go() -> send("a","y").')}, {('a', 'b')})
        before = {n: net.state(n) for n in net.names}
        with self.assertRaises(ValueError):
            net.superstep()
        self.assertEqual({n: net.state(n) for n in net.names}, before)
        self.assertEqual(net.epoch, 0)
        net.superstep(('a',))
        self.assertIn(Atom('recv', ('a', 'x')), net.state('b'))

    def test_abort_resume_and_explicit_barrier(self):
        net = Network({'a': parse('a(). a() -> b(), send("z","one"). '
                                   'b() -> c(), send("z","two").'), 'z': parse('')})
        phase = net.begin(('a',))
        self.assertEqual(phase.advance('a'), 1)
        self.assertEqual(phase.state('a'), Counter({Atom('b'): 1}))
        self.assertEqual(net.state('a'), Counter({Atom('a'): 1}))
        self.assertFalse(net.state('z'))
        with self.assertRaises(ValueError):
            net.superstep()
        phase.abort()
        self.assertEqual(net.epoch, 0)
        with self.assertRaises(ValueError):
            phase.commit()
        phase = net.begin(('a',))
        phase.advance('a')
        phase.advance('a')
        phase.commit()
        self.assertEqual(net.state('a'), Counter({Atom('c'): 1}))
        self.assertEqual(net.state('z'), Counter({Atom('recv', ('a', 'one')): 1,
                                                Atom('recv', ('a', 'two')): 1}))

    def test_policy_batch_conflict_rolls_back(self):
        net = Network({'a': parse('coin(). coin() -> x(). coin() -> y().')})
        with self.assertRaises(ValueError):
            net.superstep(policies={'a': Policy(lambda *args: args[-1])})
        self.assertEqual(net.state('a'), Counter({Atom('coin'): 1}))
        net.superstep(policies={'a': parallel_policy()})
        self.assertEqual(net.state('a'), Counter({Atom('x'): 1}))

    def test_order_independent_explicit_phase(self):
        docs = {'a': parse('go(). go() -> send("b","x").'),
                'b': parse('go(). go() -> send("a","y").')}
        a, b = Network(docs), Network(docs)
        for net, order in ((a, ('a', 'b')), (b, ('b', 'a'))):
            phase = net.begin()
            for name in order:
                phase.advance(name)
            phase.commit()
        self.assertEqual({n: a.state(n) for n in a.names}, {n: b.state(n) for n in b.names})


if __name__ == '__main__':
    unittest.main()
