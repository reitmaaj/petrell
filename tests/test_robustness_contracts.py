"""Boundary contracts and regressions for previously discovered engine defects."""
from collections import Counter
from contextlib import contextmanager
import sys
import unittest

from petrell import (Atom, Document, Game, Horn, Network, Policy, Rule, Transition, Var,
                     apply, closure, format_state, infer, parse)
from petrell.evaluator import Evaluator, Relation, join


@contextmanager
def recursion_budget(limit):
    previous = sys.getrecursionlimit()
    sys.setrecursionlimit(limit)
    try:
        yield
    finally:
        sys.setrecursionlimit(previous)


class BoundaryTests(unittest.TestCase):
    def test_zero_counts_are_not_observable(self):
        d = parse('h():-a(). a()->done(). h()->done().')
        evaluator = Evaluator(d.rules, d.clauses)
        state = Counter({Atom('a'): 0})
        self.assertFalse(evaluator.evaluate(state).derived)
        self.assertFalse(evaluator.evaluate(state).options())
        state[Atom('a')] = 1
        self.assertEqual(len(evaluator.evaluate(state).options()), 2)
        state[Atom('a')] = 0
        self.assertFalse(evaluator.evaluate(state).derived)
        self.assertFalse(evaluator.evaluate(state).options())

    def test_zero_and_positive_counts_in_printer(self):
        from petrell import format_state
        state = Counter({Atom('a'): 0, Atom('b'): 1})
        self.assertEqual(format_state(state), 'b().\n')

    def test_nonground_python_state_rejected(self):
        bad = Counter({Atom('a', (Var('X'),)): 1})
        d = parse('a(X)->b(X).')
        for action in (lambda: closure(bad, ()), lambda: tuple(infer(bad, d.rules)), lambda: apply(bad)):
            with self.assertRaises(ValueError):
                action()

    def test_snapshot_equality_does_not_confuse_multiplicity(self):
        d = parse('a(). observed():-a(). a(),a()->b().')
        e = Evaluator(d.rules, d.clauses)
        state = Counter(d.facts)
        first = e.evaluate(state)
        self.assertFalse(first.options())
        state[Atom('a')] = 2
        second = e.evaluate(state)
        self.assertIsNot(first, second)
        self.assertEqual(second.derived, first.derived)
        self.assertEqual(len(second.options()), 1)
        state[Atom('a')] = 1
        self.assertFalse(e.evaluate(state).options())
        self.assertEqual(len(second.options()), 1)

    def test_world_derived_while_not_resolving(self):
        g = Game(parse('a(). seen():-a().'), {'p': parse('b(). known():-b().')})
        self.assertEqual(g.derived('world'), {Atom('seen')})
        self.assertEqual(g.derived('p'), {Atom('known')})
        g.world_phase(0)
        self.assertEqual(g.derived('world'), {Atom('seen')})

    def test_empty_batch_no_effect_and_returned_state_is_independent(self):
        state = Counter({Atom('a'): 2})
        result = apply(state)
        self.assertEqual(result, state)
        result.clear()
        self.assertEqual(state, Counter({Atom('a'): 2}))

    def test_policy_callbacks_are_not_a_security_boundary(self):
        # Trusted local rules may explicitly construct recv facts. This test
        # documents the existing trust model; it does not assert authentication.
        net = Network({'a': parse('go(). go()->recv("b","local").'), 'b': parse('')}, channels=())
        net.superstep()
        self.assertIn(Atom('recv', ('b', 'local')), net.state('a'))
        self.assertFalse(net.state('b'))


class FixedRegressions(unittest.TestCase):
    """Reproducers of defects discovered by the frozen-engine test pyramid."""

    def test_wide_valid_pmr_rule_does_not_overflow_stack(self):
        width = 300
        doc = parse('a().' * width + ','.join(['a()'] * width) + '->done().')
        with recursion_budget(250):
            options = tuple(infer(Counter(doc.facts), doc.rules))
        self.assertEqual(len(options), 1)
        self.assertEqual(apply(Counter(doc.facts), options[0]), Counter({Atom('done'): 1}))

    def test_wide_valid_horn_rule_does_not_overflow_stack(self):
        width = 300
        doc = parse('a(). h():-' + ','.join(['a()'] * width) + '.')
        with recursion_budget(250):
            result = closure(Counter(doc.facts), doc.clauses)
        self.assertEqual(result, {Atom('h')})

    def test_negative_multiset_counts_rejected_at_python_api(self):
        with self.assertRaises(ValueError):
            apply(Counter({Atom('a'): -1}))

    def test_fractional_multiset_counts_rejected_at_python_api(self):
        with self.assertRaises(ValueError):
            tuple(infer(Counter({Atom('a'): 1.5}), parse('a()->b().').rules))

    def test_unsupported_python_constant_rejected_at_document_construction(self):
        with self.assertRaises(ValueError):
            Document((Atom('a', (1.5,)),), ())

    def test_invalid_python_predicate_rejected_at_document_construction(self):
        with self.assertRaises(ValueError):
            Document((Atom('bad-name'),), ())


    def test_bad_counts_rejected_even_when_equal_to_cached_state(self):
        doc = parse('a(). a()->b(). h():-a().')
        evaluator = Evaluator(doc.rules, doc.clauses)
        state = Counter(doc.facts)
        original = evaluator.evaluate(state)
        for count in (1.0, True, 0.0, False, -1, 1.5):
            bad = Counter({Atom('a'): count})
            for operation in (evaluator.evaluate, lambda s: closure(s, doc.clauses),
                              lambda s: tuple(infer(s, doc.rules)), lambda s: apply(s), format_state):
                with self.subTest(count=count, operation=operation), self.assertRaises(ValueError):
                    operation(bad)
        self.assertIs(evaluator.evaluate(state), original)

    def test_invalid_terms_and_identifiers_in_rules_and_clauses(self):
        for atom in (Atom('bad-name'), Atom('_hidden'), Atom('e\u0301'),
                     Atom('p', (True,)), Atom('p', (1.0,)), Atom('p', (None,)),
                     Atom('p', ('\ud800',)), Atom('p', (Var('bad-var'),))):
            rule = Rule((atom,), (Atom('out'),))
            clause = Horn(Atom('h'), (atom,))
            for operation in (lambda: Document((), (rule,)),
                              lambda: Document((), (), (clause,)),
                              lambda: tuple(infer(Counter(), (rule,))),
                              lambda: closure(Counter(), (clause,))):
                with self.subTest(atom=repr(atom)), self.assertRaises(ValueError):
                    operation()

    def test_invalid_ground_atoms_in_state_and_transition(self):
        valid = Counter({Atom('p', (1,)): 1})
        e = Evaluator((), ())
        e.evaluate(valid)
        for atom in (Atom('p', (True,)), Atom('p', (1.0,)), Atom('bad-name'),
                     Atom('p', ('\ud800',))):
            bad = Counter({atom: 1})
            for operation in (e.evaluate, format_state, lambda s: apply(s)):
                with self.subTest(atom=repr(atom)), self.assertRaises(ValueError):
                    operation(bad)
            with self.assertRaises(ValueError):
                apply(valid, Transition(0, (), (atom,)))
            with self.assertRaises(ValueError):
                apply(valid, Transition(0, (atom,), ()))
        self.assertEqual(valid, Counter({Atom('p', (1,)): 1}))

    def test_invalid_component_name_cannot_enter_mailbox(self):
        with self.assertRaises(ValueError):
            Network({'\ud800': parse('')})

    def test_wide_branching_match_restores_resources_and_order(self):
        width = 1100
        text = 'p(1).p(2).' + 'a().' * width
        text += 'p(X),' + ','.join(['a()'] * width) + ',p(Y)->out(X,Y).'
        text += 'p(X)->single(X).'
        doc = parse(text)
        state = Counter(doc.facts)
        opts = tuple(infer(state, doc.rules))
        self.assertEqual([t.rhs[0] for t in opts],
                         [Atom('out', (1, 2)), Atom('out', (2, 1)),
                          Atom('single', (1,)), Atom('single', (2,))])
        self.assertEqual(state[Atom('a')], width)

    def test_join_early_close_releases_all_reservations(self):
        a, b = Atom('a', (1,)), Atom('b', (2,))
        remaining = Counter({a: 1, b: 1})
        patterns = (Atom('a', (Var('X'),)), Atom('b', (Var('Y'),)))
        iterator = join(patterns, {a.signature: Relation((a,)), b.signature: Relation((b,))}, remaining)
        self.assertEqual(next(iterator), {Var('X'): 1, Var('Y'): 2})
        self.assertEqual(remaining[a], 0)
        self.assertEqual(remaining[b], 0)
        iterator.close()
        self.assertEqual(remaining, Counter({a: 1, b: 1}))
