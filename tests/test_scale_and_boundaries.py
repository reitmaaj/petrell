"""Large-but-bounded workloads, metamorphic checks, and cache ownership."""
from collections import Counter
from itertools import product
from random import Random
import unittest

from petrell import Atom, Component, Game, Network, Policy, apply, closure, infer, parallel_policy, parse
from petrell.evaluator import Evaluator


class EvaluatorScaleTests(unittest.TestCase):
    def test_long_dependency_chain_beyond_python_recursion_limit(self):
        n = 1200
        text = 'base(). p0():-base().' + ''.join(f'p{i}():-p{i-1}().' for i in range(1, n))
        doc = parse(text)
        evaluator = Evaluator(doc.rules, doc.clauses)
        state = Counter(doc.facts)
        self.assertEqual(len(evaluator.groups), n)
        self.assertEqual(len(evaluator.evaluate(state).derived), n)
        self.assertIn(Atom(f'p{n-1}'), evaluator.evaluate(state).derived)
        self.assertFalse(evaluator.evaluate(Counter()).derived)
        self.assertEqual(len(evaluator.evaluate(state).derived), n)

    def test_large_reachability_chain_bridge_deletion_and_restore(self):
        n = 600
        doc = parse('origin(0). ' + ''.join(f'edge({i},{i+1}).' for i in range(n-1)) +
                    'reach(X):-origin(X). reach(Y):-reach(X),edge(X,Y). '
                    'reach(X),ticket(X)->arrived(X).')
        e = Evaluator(doc.rules, doc.clauses)
        state = Counter(doc.facts)
        for i in range(0, n, 10):
            state[Atom('ticket', (i,))] = 1
        snap = e.evaluate(state)
        self.assertEqual(snap.derived, {Atom('reach', (i,)) for i in range(n)})
        self.assertEqual(len(snap.options()), 60)
        bridge = Atom('edge', (n//2-1, n//2))
        del state[bridge]
        short = e.evaluate(state)
        self.assertEqual(short.derived, {Atom('reach', (i,)) for i in range(n//2)})
        self.assertEqual(len(short.options()), 30)
        self.assertEqual(len(snap.derived), n)
        self.assertEqual(len(snap.options()), 60)
        state[bridge] = 1
        self.assertEqual(e.evaluate(state).derived, snap.derived)
        self.assertEqual(e.evaluate(state).options(), snap.options())

    def test_dense_graph_closure_and_multiple_proofs(self):
        n = 14
        d = parse('reach(X,Y):-edge(X,Y). reach(X,Z):-reach(X,Y),edge(Y,Z).')
        e = Evaluator(d.rules, d.clauses)
        state = Counter({Atom('edge', (x, y)): 1 for x, y in product(range(n), repeat=2) if x != y})
        full = {Atom('reach', (x, y)) for x, y in product(range(n), repeat=2)}
        self.assertEqual(e.evaluate(state).derived, full)
        for i in range(n-1):
            del state[Atom('edge', (i, i+1))]
        self.assertEqual(e.evaluate(state).derived, full)
        for a in list(state):
            if 0 in a.args:
                del state[a]
        self.assertEqual(e.evaluate(state).derived, {a for a in full if 0 not in a.args})

    def test_large_multiset_many_independent_rewrites(self):
        n = 600
        d = parse('item(X),valid(X)->used(X). valid(X):-key(X).')
        state = Counter({Atom('item', (i,)): 2 for i in range(n)})
        state.update(Atom('key', (i,)) for i in range(n))
        e = Evaluator(d.rules, d.clauses)
        before = e.evaluate(state)
        self.assertEqual(len(before.options()), n)
        state2 = before.apply(before.options())
        after = e.evaluate(state2)
        self.assertEqual(len(after.options()), n)
        self.assertEqual(after.derived, before.derived)
        state3 = after.apply(after.options())
        self.assertFalse(e.evaluate(state3).options())
        self.assertEqual(sum(n for a, n in state3.items() if a.name == 'used'), 2*n)
        self.assertEqual(sum(n for a, n in state.items() if a.name == 'item'), 2*n)

    def test_old_snapshots_survive_long_cache_churn(self):
        d = parse('has(X):-item(X). item(X),has(X)->done(X).')
        e = Evaluator(d.rules, d.clauses)
        snapshots = []
        for i in range(100):
            s = Counter({Atom('item', (i,)): i+1})
            snap = e.evaluate(s)
            if i % 10 == 0:
                snapshots.append((i, snap))
            s.clear()
            self.assertEqual(snap.derived, {Atom('has', (i,))})
        for i, snap in snapshots:
            self.assertEqual(snap.derived, {Atom('has', (i,))})
            t, = snap.options()
            self.assertEqual(snap.apply((t,))[Atom('item', (i,))], i)

    def test_input_order_metamorphism(self):
        rng = Random(444)
        text = 'edge(1,2). edge(2,3). edge(3,1). token(1). token(2). token(2). '
        rules = 'path(X,Y):-edge(X,Y). path(X,Z):-path(X,Y),edge(Y,Z). token(X),path(X,Y)->token(Y).'
        d = parse(text + rules)
        expected = tuple(infer(Counter(d.facts), d.rules, d.clauses))
        for _ in range(40):
            facts = list(d.facts)
            rng.shuffle(facts)
            self.assertEqual(tuple(infer(Counter(facts), d.rules, d.clauses)), expected)
            self.assertEqual(closure(Counter(facts), reversed(d.clauses)), closure(Counter(facts), d.clauses))

    def test_unused_rule_and_predicate_do_not_change_results(self):
        d = parse('p(1). h(X):-p(X). p(X),h(X)->done(X).')
        extended = parse('p(1). unrelated(9). h(X):-p(X). unused(X):-missing(X). p(X),h(X)->done(X). missing(X)->other(X).')
        s, t = Counter(d.facts), Counter(extended.facts)
        self.assertEqual(tuple(infer(s, d.rules, d.clauses)), tuple(infer(t, extended.rules, extended.clauses)))
        self.assertEqual(closure(s, d.clauses), closure(t, extended.clauses))


class NetworkScaleTests(unittest.TestCase):
    def test_many_idle_nodes_and_sparse_activation(self):
        docs = {f'n{i:03}': parse('idle().') for i in range(160)}
        docs['source'] = parse('go(). go()->send("n159","x"),go().')
        net = Network(docs, {('source', 'n159')})
        for _ in range(200):
            self.assertEqual(net.superstep(('source',)), {'source': 1})
        self.assertEqual(net.epoch, 200)
        for n in docs:
            if n == 'source':
                self.assertEqual(net.state(n), Counter({Atom('go'): 1}))
            elif n == 'n159':
                self.assertEqual(net.state(n), Counter({Atom('idle'): 1, Atom('recv', ('source', 'x')): 200}))
            else:
                self.assertEqual(net.state(n), Counter({Atom('idle'): 1}))

    def test_wide_fan_in_with_local_recursive_inference(self):
        n = 48
        docs = {f'c{i:02}': parse(f'go(). go()->send("hub","edge",{i},{i+1}).') for i in range(n)}
        docs['hub'] = Component(parse('seed(0). link(X,Y):-recv(P,"edge",X,Y). '
                                      'reach(X):-seed(X). reach(Y):-reach(X),link(X,Y). '
                                      'recv(P,"edge",X,Y),reach(Y)->accepted(Y).'), parallel_policy())
        net = Network(docs, {(p, 'hub') for p in docs if p != 'hub'})
        net.superstep()
        self.assertEqual(len([a for a in net.derived('hub') if a.name == 'reach']), n+1)
        self.assertEqual(net.superstep(('hub',)), {'hub': 1})
        self.assertEqual(net.state('hub'), Counter([Atom('seed', (0,))] + [Atom('accepted', (i,)) for i in range(1, n+1)]))
        self.assertEqual(net.derived('hub'), {Atom('reach', (0,))})

    def test_committed_queries_during_staged_selection(self):
        net = Network({'a': parse('p(0). p(0)->p(1). p(1)->p(2). seen(X):-p(X).')})
        seen = []

        def choose(name, state, options):
            self.assertEqual(net.derived(name), {Atom('seen', (0,))})
            self.assertEqual(net.state(name), Counter({Atom('p', (0,)): 1}))
            self.assertEqual(net.options(name)[0].rhs, (Atom('p', (1,)),))
            seen.append(state)
            return options[0]

        net.superstep(policies={'a': Policy(choose, 5)})
        self.assertEqual(seen, [Counter({Atom('p', (0,)): 1}), Counter({Atom('p', (1,)): 1})])
        self.assertEqual(net.derived('a'), {Atom('seen', (2,))})

    def test_nonterminating_local_rule_budget_is_exact(self):
        net = Network({'a': parse('->tick().')})
        for budget in (0, 1, 10, 100):
            before = net.state('a')[Atom('tick')]
            self.assertEqual(net.superstep(policies={'a': Policy(budget=budget)}), {'a': budget})
            self.assertEqual(net.state('a')[Atom('tick')], before+budget)

    def test_large_world_resume_preserves_every_message(self):
        source = 'counter(0). ' + ''.join(f'counter({i})->counter({i+1}),send("p","count",{i}).' for i in range(120))
        g = Game(parse(source), {'p': parse('')})
        for _ in range(11):
            self.assertEqual(g.world_phase(10), 10)
            self.assertFalse(g.state('p'))
        self.assertEqual(g.world_phase(10), 10)
        self.assertEqual(g.state('world'), Counter({Atom('counter', (120,)): 1}))
        self.assertEqual(g.state('p'), Counter(Atom('recv', ('world', 'count', i)) for i in range(120)))
