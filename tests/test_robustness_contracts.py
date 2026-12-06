"""Boundary contracts and explicit reproductions of frozen-engine limitations."""
from collections import Counter
from contextlib import contextmanager
import sys
import unittest

from petrell import Atom, Document, Game, Network, Policy, Var, apply, closure, infer, parse
from petrell.evaluator import Evaluator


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


class KnownLimitations(unittest.TestCase):
    """Desired hardening properties, not claims about the existing contract.

    Expected failures are visible in normal test output. Unexpected success
    requires review/removal of the marker after a future engine correction.
    """

    @unittest.expectedFailure
    def test_wide_valid_pmr_rule_does_not_overflow_stack(self):
        width = 300
        doc = parse('a().' * width + ','.join(['a()'] * width) + '->done().')
        with recursion_budget(250):
            options = tuple(infer(Counter(doc.facts), doc.rules))
        self.assertEqual(len(options), 1)
        self.assertEqual(apply(Counter(doc.facts), options[0]), Counter({Atom('done'): 1}))

    @unittest.expectedFailure
    def test_wide_valid_horn_rule_does_not_overflow_stack(self):
        width = 300
        doc = parse('a(). h():-' + ','.join(['a()'] * width) + '.')
        with recursion_budget(250):
            result = closure(Counter(doc.facts), doc.clauses)
        self.assertEqual(result, {Atom('h')})

    @unittest.expectedFailure
    def test_negative_multiset_counts_rejected_at_python_api(self):
        with self.assertRaises(ValueError):
            apply(Counter({Atom('a'): -1}))

    @unittest.expectedFailure
    def test_fractional_multiset_counts_rejected_at_python_api(self):
        with self.assertRaises(ValueError):
            tuple(infer(Counter({Atom('a'): 1.5}), parse('a()->b().').rules))

    @unittest.expectedFailure
    def test_unsupported_python_constant_rejected_at_document_construction(self):
        with self.assertRaises(ValueError):
            Document((Atom('a', (1.5,)),), ())

    @unittest.expectedFailure
    def test_invalid_python_predicate_rejected_at_document_construction(self):
        with self.assertRaises(ValueError):
            Document((Atom('bad-name'),), ())
