"""Finite-model oracles and adversarial resource calculus tests."""
from collections import Counter
from itertools import product, combinations
from random import Random
import unittest

from petrell import Atom, Document, Horn, Rule, Transition, Var, apply, closure, infer, parse
from petrell.evaluator import Evaluator, Relation, GrowingRelation, dependency_groups
from petrell.network import maximal_batch
from petrell.pmr import format_atom


def subst(atom, assignment):
    return Atom(atom.name, tuple(assignment.get(x, x) for x in atom.args))


def assignments(atoms, domain):
    names = sorted({x for a in atoms for x in a.args if isinstance(x, Var)}, key=lambda x: x.name)
    for values in product(domain, repeat=len(names)):
        yield dict(zip(names, values))


def model(doc, state):
    """Independent propositional grounding followed by forward chaining."""
    base = {a for a, n in state.items() if n > 0}
    patterns = [a for c in doc.clauses for a in (c.head,) + c.body]
    patterns += [a for r in doc.rules for a in r.lhs + r.rhs]
    domain = {x for a in list(base) + patterns for x in a.args if not isinstance(x, Var)}
    implications = [(subst(c.head, b), frozenset(subst(a, b) for a in c.body))
                    for c in doc.clauses for b in assignments(c.body, domain)]
    facts = set(base)
    while True:
        new = {head for head, body in implications if body <= facts} - facts
        if not new:
            break
        facts |= new
    derived = facts - base
    idb = {c.head.signature for c in doc.clauses}
    enabled = set()
    for i, r in enumerate(doc.rules):
        for b in assignments(r.lhs, domain):
            lhs = tuple(subst(a, b) for a in r.lhs if a.signature not in idb)
            guards = tuple(subst(a, b) for a in r.lhs if a.signature in idb)
            rhs = tuple(subst(a, b) for a in r.rhs)
            if set(guards) <= derived and all(state[a] >= n for a, n in Counter(lhs).items()):
                enabled.add(Transition(i, lhs, rhs, guards))
    return frozenset(derived), enabled


def expected_apply(state, batch):
    counts = dict(state)
    for t in batch:
        for a in t.lhs:
            counts[a] = counts.get(a, 0) - 1
    if min(counts.values(), default=0) < 0:
        raise ValueError('conflict')
    for t in batch:
        for a in t.rhs:
            counts[a] = counts.get(a, 0) + 1
    return Counter({a: n for a, n in counts.items() if n})


class FiniteModelTests(unittest.TestCase):
    def check_model(self, doc, state, evaluator):
        derived, expected = model(doc, state)
        snapshot = evaluator.evaluate(state)
        self.assertEqual(snapshot.derived, derived)
        options = snapshot.options()
        self.assertEqual(set(options), expected)
        self.assertEqual(len(options), len(expected))
        for t in options:
            self.assertEqual(snapshot.apply((t,)), expected_apply(state, (t,)))
        self.assertIs(evaluator.evaluate(state.copy()), snapshot)
        return options

    def test_exhaustive_binary_relations_and_multiplicity(self):
        d = parse('same(X):-edge(X,X). path(X,Y):-edge(X,Y). '
                  'path(X,Z):-path(X,Y),edge(Y,Z). '
                  'pair(X,Y):-path(X,Y),path(Y,X). '
                  'token(X),token(X),same(X)->double(X). '
                  'token(X),path(X,Y)->token(Y). '
                  'token(X),token(Y),pair(X,Y)->meet(X,Y). '
                  'edge(X,Y)->removed(X,Y). -> pulse().')
        evaluator = Evaluator(d.rules, d.clauses)
        edges = tuple(Atom('edge', (x, y)) for x, y in product(range(2), repeat=2))
        tokens = (Atom('token', (0,)), Atom('token', (1,)))
        for bits in product(range(2), repeat=4):
            for counts in product(range(3), repeat=2):
                with self.subTest(bits=bits, counts=counts):
                    state = Counter({a: n for a, n in zip(edges + tokens, bits + counts) if n})
                    self.check_model(d, state, evaluator)

    def test_random_programs_against_ground_oracle(self):
        rng = Random(782)
        x, y = Var('X'), Var('Y')
        domain = (0, 1, 'a')
        for program in range(90):
            clauses = []
            # Every predicate receives a seed rule; random recursive rules can
            # create arbitrary SCCs, joins, repeated variables and cycles.
            for head in ('p', 'q', 'r'):
                clauses.append(Horn(Atom(head, (x,)), (Atom('seed', (x,)),)))
                for _ in range(2):
                    body = (Atom(rng.choice(('p', 'q', 'r', 'seed')), (x,)),
                            Atom('edge', (x, y)),
                            Atom(rng.choice(('p', 'q', 'r', 'seed')), (y,)))
                    clauses.append(Horn(Atom(head, (rng.choice((x, y, 0)),)), body))
            rules = tuple(Rule((Atom('token', (x,)), Atom(h, (x,)), Atom('edge', (x, y))),
                               (Atom('token', (y,)),)) for h in ('p', 'q', 'r'))
            doc = Document((), rules, tuple(clauses))
            e = Evaluator(rules, clauses)
            state = Counter()
            atoms = [Atom('edge', v) for v in product(domain, repeat=2)]
            atoms += [Atom(h, (v,)) for h in ('seed', 'token') for v in domain]
            for step in range(5):
                for a in rng.sample(atoms, 4):
                    state[a] = rng.randrange(3)
                with self.subTest(program=program, step=step):
                    self.check_model(doc, +state, e)

    def test_monotonicity_and_deletion_recovery(self):
        d = parse('reach(X,Y):-edge(X,Y). reach(X,Z):-reach(X,Y),reach(Y,Z).')
        e = Evaluator(d.rules, d.clauses)
        state = Counter()
        atoms = [Atom('edge', (x, y)) for x, y in product(range(3), repeat=2)]
        prior = frozenset()
        for a in atoms:
            state[a] = 1
            now = e.evaluate(state).derived
            self.assertLessEqual(prior, now)
            prior = now
        self.assertEqual(len(prior), 9)
        for a in reversed(atoms):
            del state[a]
            now = e.evaluate(state).derived
            self.assertLessEqual(now, prior)
            self.assertEqual(now, model(d, state)[0])
            prior = now
        self.assertFalse(prior)

    def test_arity_and_type_isolation(self):
        d = parse('p(). p(1). p("1"). p(1,1). p(2,1). '
                  'p(X,Y,Z):-p(X,Y),p(Z). p(X)->one(X). p()->zero(). '
                  'p(X,X)->equal(X). p(X,Y,Z)->triple(X,Y,Z).')
        self.check_model(d, Counter(d.facts), Evaluator(d.rules, d.clauses))
        self.assertEqual(len(closure(Counter(d.facts), d.clauses)), 4)

    def test_recursive_nullary_and_unseeded_cycle(self):
        d = parse('base(). a():-base(). b():-a(). a():-b(). c():-d(). d():-c(). '
                  'b()->x(). c()->y().')
        e = Evaluator(d.rules, d.clauses)
        self.assertEqual(e.evaluate(Counter(d.facts)).derived, {Atom('a'), Atom('b')})
        self.assertFalse(e.evaluate(Counter()).derived)
        self.assertEqual(e.evaluate(Counter(d.facts)).derived, {Atom('a'), Atom('b')})


class ResourceTests(unittest.TestCase):
    def test_all_small_batches_against_resource_oracle(self):
        d = parse('a(),a()->b(). a(),b()->c(). b()->a(). ->c(). c()->. a()->a().')
        for counts in product(range(3), repeat=3):
            state = Counter({Atom(n): v for n, v in zip('abc', counts) if v})
            old = state.copy()
            options = tuple(infer(state, d.rules))
            for size in range(4):
                for batch in product(options, repeat=size):
                    try:
                        expected = expected_apply(state, batch)
                    except ValueError:
                        with self.assertRaises(ValueError):
                            apply(state, *batch)
                    else:
                        self.assertEqual(apply(state, *batch), expected)
                    self.assertEqual(state, old)

    def test_outputs_do_not_fund_same_wave(self):
        d = parse('a(). a()->b(). b()->c().')
        s = Counter(d.facts)
        first, = infer(s, d.rules)
        next_state = apply(s, first)
        second, = infer(next_state, d.rules)
        with self.assertRaises(ValueError):
            apply(s, first, second)
        self.assertEqual(apply(next_state, second), Counter({Atom('c'): 1}))

    def test_guard_and_write_can_coexist(self):
        d = parse('key(). job(1). job(2). open():-key(). '
                  'job(X),open()->done(X). key()->.')
        s = Counter(d.facts)
        batch = maximal_batch(s, tuple(infer(s, d.rules, d.clauses)))
        self.assertEqual(len(batch), 3)
        next_state = apply(s, *batch, clauses=d.clauses)
        self.assertEqual(next_state, Counter({Atom('done', (1,)): 1, Atom('done', (2,)): 1}))
        self.assertFalse(closure(next_state, d.clauses))

    def test_stale_guard_and_bad_transition_fields(self):
        d = parse('a(). view():-a(). view()->b().')
        s = Counter(d.facts)
        t, = infer(s, d.rules, d.clauses)
        for state, transition in ((Counter(), t), (s, Transition(0, (Atom('view'),), ())),
                                  (s, Transition(0, (), (Atom('view'),))),
                                  (s, Transition(0, (), (), (Atom('a'),))),
                                  (s, Transition(0, (), (Atom('q', (Var('X'),)),))),
                                  (s, Transition(0, (Atom('q', (Var('X'),)),), ())),
                                  (s, Transition(0, (), (), (Atom('q', (Var('X'),)),)))):
            with self.subTest(transition=repr(transition)), self.assertRaises(ValueError):
                apply(state, transition, clauses=d.clauses)

    def test_high_counts_do_not_duplicate_options(self):
        a = Atom('a')
        t, = infer(Counter({a: 10**80}), parse('a()->b().').rules)
        state = Counter({a: 10**80})
        self.assertEqual(apply(state, t, t), Counter({a: 10**80-2, Atom('b'): 2}))

    def test_arbitration_maximal_not_maximum(self):
        d = parse('a(). b(). a(),b()->both(). a()->x(). b()->y().')
        state = Counter(d.facts)
        options = tuple(infer(state, d.rules))
        self.assertEqual(maximal_batch(state, options), options[:1])
        self.assertEqual(maximal_batch(state, options, lambda x: x[-1]), (options[2], options[1]))

    def test_random_arbitration_is_maximal_and_feasible(self):
        rng = Random(904)
        atoms = [Atom('r', (i,)) for i in range(8)]
        for _ in range(250):
            s = Counter({a: rng.randrange(4) for a in atoms})
            options = tuple(Transition(i, tuple(rng.choices(atoms, k=rng.randrange(5))), ()) for i in range(18))
            batch = maximal_batch(s, options, rng.choice)
            self.assertEqual(len(set(batch)), len(batch))
            rest = s.copy()
            rest.subtract(a for t in batch for a in t.lhs)
            self.assertTrue(all(n >= 0 for n in rest.values()))
            for t in set(options) - set(batch):
                self.assertTrue(any(rest[a] < n for a, n in Counter(t.lhs).items()))
            self.assertEqual(apply(s, *batch), +rest)


class InternalIndexTests(unittest.TestCase):
    def test_bound_masks_and_order(self):
        rows = [Atom('p', (x, y)) for x, y in product((0, 1, 10, 'a'), repeat=2)]
        relation = Relation(rows)
        x, y = Var('X'), Var('Y')
        for pattern, binding in ((Atom('p', (x, y)), {}), (Atom('p', (x, y)), {x: 1}),
                                 (Atom('p', (0, y)), {}), (Atom('p', (x, 1)), {x: 10}),
                                 (Atom('p', (x, y)), {y: 'a'}), (Atom('p', (9, y)), {})):
            expected = {a for a in rows if all((t not in binding or binding[t] == v) if isinstance(t, Var) else t == v for t, v in zip(pattern.args, a.args))}
            self.assertEqual(set(relation.candidates(pattern, binding, False)), expected)
            self.assertEqual(tuple(relation.candidates(pattern, binding, True)), tuple(sorted(expected, key=format_atom)))

    def test_growing_relation_indexes_follow_extensions(self):
        relation = GrowingRelation()
        p = Atom('p', (1, Var('Y')))
        relation.extend({Atom('p', (1, 2))})
        self.assertEqual(set(relation.candidates(p, {}, False)), {Atom('p', (1, 2))})
        relation.extend({Atom('p', (1, 3)), Atom('p', (2, 4))})
        self.assertEqual(set(relation.candidates(p, {}, False)), {Atom('p', (1, 2)), Atom('p', (1, 3))})

    def test_dependency_groups_topological_and_complete(self):
        d = parse('a(X):-base(X). b(X):-a(X). a(X):-b(X). c(X):-b(X). '
                  'd(X):-c(X). e(X):-d(X),e(X). f(X):-f(X).')
        groups = dependency_groups(d.clauses)
        seen = set()
        heads = {c.head.signature for c in d.clauses}
        for group, inputs, seeds, recursive in groups:
            self.assertFalse(set(group) & seen)
            self.assertLessEqual(set(inputs) & heads, seen)
            self.assertTrue(all(c.head.signature in group for c in seeds))
            self.assertTrue(all(pos and all(c.body[i].signature in group for i in pos) for c, pos in recursive))
            seen.update(group)
        self.assertEqual(seen, heads)
        self.assertIn({('a', 1), ('b', 1)}, [set(g[0]) for g in groups])
