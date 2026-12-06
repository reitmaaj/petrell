"""Differential checks against the original full-scan, naive-LFP algorithms."""
from collections import Counter, defaultdict
from random import Random
import unittest

from petrell import Atom, Network, Policy, Transition, Var, apply, closure, infer, maximal_batch, parse
from petrell.evaluator import Evaluator
from petrell.network import first
from petrell.pmr import format_atom, ground


def reference_bindings(patterns, facts, remaining=None, idb=frozenset()):
    index = defaultdict(list)
    for a in sorted(facts, key=format_atom):
        index[a.signature].append(a)

    def match(i, binding):
        if i == len(patterns):
            yield binding
            return
        p = patterns[i]
        linear = remaining is not None and p.signature not in idb
        for fact in index[p.signature]:
            if linear and remaining[fact] <= 0:
                continue
            b = binding.copy()
            for x, y in zip(p.args, fact.args):
                if isinstance(x, Var):
                    if b.setdefault(x, y) != y:
                        break
                elif x != y:
                    break
            else:
                if linear:
                    remaining[fact] -= 1
                yield from match(i + 1, b)
                if linear:
                    remaining[fact] += 1
    yield from match(0, {})


def reference_closure(state, clauses):
    base = {a for a, n in state.items() if n > 0}
    result = set()
    while True:
        new = {ground(c.head, b) for c in clauses
               for b in reference_bindings(c.body, base | result)} - result
        if not new:
            return frozenset(result)
        result.update(new)


def reference_options(state, doc):
    derived = reference_closure(state, doc.clauses)
    facts = {a for a, n in state.items() if n > 0} | derived
    idb = {c.head.signature for c in doc.clauses}
    return tuple(Transition(i, tuple(ground(a, b) for a in r.lhs if a.signature not in idb),
                            tuple(ground(a, b) for a in r.rhs),
                            tuple(ground(a, b) for a in r.lhs if a.signature in idb))
                 for i, r in enumerate(doc.rules)
                 for b in reference_bindings(r.lhs, facts, Counter(state), idb))


def reference_batch(state, options, select):
    remaining, candidates, result = state.copy(), list(dict.fromkeys(options)), []
    while candidates:
        eligible = tuple(t for t in candidates if all(remaining[a] >= n for a, n in Counter(t.lhs).items()))
        if not eligible:
            break
        t = select(eligible)
        result.append(t)
        remaining -= Counter(t.lhs)
        candidates.remove(t)
    return tuple(result)


class EvaluatorTests(unittest.TestCase):
    def test_recursive_mutation_differential(self):
        doc = parse('path(X,Y) :- edge(X,Y). '
                    'path(X,Z) :- path(X,Y), path(Y,Z). '
                    'alternate(X,Y) :- path(X,Y). path(X,Y) :- alternate(X,Y). '
                    'path(X,Y) :- backup(X,Y). loop(X) :- loop(X). '
                    'cycle(X) :- path(X,X). seen(X) :- path(0,X). '
                    'seen(X), token(X), token(X) -> result(X). '
                    'path(X,Y), token(X) -> result(Y). '
                    'cycle(X), seen(X) -> cycle_result(X). '
                    'token(X), token(Y) -> pair(X,Y). '
                    '-> tick().')
        evaluator = Evaluator(doc.rules, doc.clauses)
        rng = Random(23)
        values = (0, 1, 2, 10, 'a', '"')
        state = Counter({Atom('token', (x,)): 2 for x in values})
        for i in range(100):
            a = Atom(rng.choice(('edge', 'backup')), (rng.choice(values), rng.choice(values)))
            if state[a] and rng.random() < .6:
                state[a] -= 1
                if not state[a]:
                    del state[a]
            else:
                state[a] += 1
            if i % 4 == 0:
                state[Atom('irrelevant')] += 1
            snap = evaluator.evaluate(state)
            self.assertEqual(snap.derived, reference_closure(state, doc.clauses))
            self.assertEqual(snap.options(), reference_options(state, doc))
            self.assertIs(evaluator.evaluate(state.copy()), snap)
            if snap.options():
                t = rng.choice(snap.options())
                expected = (state - Counter(t.lhs)) + Counter(t.rhs)
                self.assertEqual(snap.apply((t,)), expected)
                self.assertEqual(apply(state, t, clauses=doc.clauses), expected)

    def test_support_cache_and_alternate_proofs(self):
        doc = parse('a(1). a(1). b(1). p(X) :- a(X). p(X) :- b(X). '
                    'q(X) :- p(X). job(X), q(X) -> done(X).')
        e = Evaluator(doc.rules, doc.clauses)
        state = Counter(doc.facts)
        snap = e.evaluate(state)
        p, q = snap._relations[('p', 1)], snap._relations[('q', 1)]
        state[Atom('a', (1,))] -= 1
        state[Atom('job', (1,))] += 1
        snap = e.evaluate(state)
        self.assertIs(snap._relations[('p', 1)], p)
        self.assertIs(snap._relations[('q', 1)], q)
        transition, = snap.options()
        del state[Atom('a', (1,))]
        snap = e.evaluate(state)
        self.assertIs(snap._relations[('p', 1)], p)
        self.assertIs(snap._relations[('q', 1)], q)
        del state[Atom('b', (1,))]
        snap = e.evaluate(state)
        self.assertFalse(snap.derived)
        self.assertFalse(snap.options())
        with self.assertRaises(ValueError):
            snap.apply((transition,))
        state[Atom('b', (1,))] += 1
        self.assertEqual(e.evaluate(state).options(), (transition,))

    def test_rollback_and_delivery_cache(self):
        net = Network({'a': parse('go(). go() -> send("b","x").'),
                       'b': parse('ready() :- recv("a","x"). '
                                  'recv("a","x"), ready() -> done().')})
        self.assertFalse(net.derived('b'))
        phase = net.begin(('a',))
        phase.advance('a')
        self.assertFalse(phase.options('a'))
        phase.abort()
        self.assertEqual(len(net.options('a')), 1)
        net.superstep(('a',))
        self.assertEqual(net.derived('b'), {Atom('ready')})
        phase = net.begin(('b',))
        phase.advance('b')
        self.assertFalse(phase.derived('b'))
        phase.abort()
        self.assertEqual(net.derived('b'), {Atom('ready')})
        net.superstep(('b',))
        self.assertFalse(net.derived('b'))
        self.assertEqual(net.state('b'), Counter({Atom('done'): 1}))

    def test_arbitration_order_differential(self):
        rng = Random(87)
        atoms = tuple(Atom('r', (i,)) for i in range(6))
        for _ in range(200):
            state = Counter({a: rng.randrange(5) for a in atoms})
            options = tuple(Transition(i, tuple(rng.choices(atoms, k=rng.randrange(5))), ())
                            for i in range(25))
            options += options[:3]
            self.assertEqual(maximal_batch(state, options), reference_batch(state, options, first))
            a, b = Random(5), Random(5)
            menus_a, menus_b = [], []

            def choose_a(opts):
                menus_a.append(opts)
                return a.choice(opts)

            def choose_b(opts):
                menus_b.append(opts)
                return b.choice(opts)

            self.assertEqual(maximal_batch(state, options, choose_a), reference_batch(state, options, choose_b))
            self.assertEqual(menus_a, menus_b)

    def test_public_one_shot_and_repeated_variables(self):
        doc = parse('edge(1,1). edge(1,2). token(1). token(1). '
                    'same(X) :- edge(X,X). '
                    'edge(X,X), token(X), token(X), same(X) -> done(X).')
        state = Counter(doc.facts)
        self.assertEqual(closure(state, doc.clauses), reference_closure(state, doc.clauses))
        self.assertEqual(tuple(infer(state, doc.rules, doc.clauses)), reference_options(state, doc))


if __name__ == '__main__':
    unittest.main()
