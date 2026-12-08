"""Differential checks for native ordinal query primitives."""
from itertools import product
from random import Random
import unittest

from cat89 import BudgetExhausted, DomainError
from cat89.query import EqualityIndex, GuardOrder, distinct, parameter_rows


class OrdinalQueryTests(unittest.TestCase):
    def test_cartesian_bindings(self):
        for domains in product(range(4), repeat=3):
            for fixed in product((None, 0), repeat=3):
                if any(n == 0 for n in domains):
                    expected = ()
                else:
                    expected = tuple(product(*(range(n) if v is None else (v,)
                                               for n, v in zip(domains, fixed))))
                self.assertEqual(parameter_rows(domains, fixed, 100), expected)
                if expected:
                    with self.assertRaises(BudgetExhausted):
                        parameter_rows(domains, fixed, len(expected)-1)
        self.assertEqual(parameter_rows((), (), 1), ((),))
        with self.assertRaises(DomainError):
            parameter_rows((2,), (2,), 10)

    def test_guard_order(self):
        rng = Random(13)
        for _ in range(100):
            domains = tuple(rng.randrange(1, 8) for _ in range(5))
            masks = tuple(tuple(bool(rng.randrange(2)) for _ in domains)
                          for _ in range(7))
            order = GuardOrder(domains, masks)
            remaining = [True] * len(masks)
            bound = [False] * len(domains)
            from math import prod
            for _ in masks:
                expected = min((i for i in range(len(masks)) if remaining[i]),
                               key=lambda i: prod(d for d, m, b in zip(domains, masks[i], bound)
                                                  if m and not b))
                self.assertEqual(order.choose(remaining, bound), expected)
                remaining[expected] = False
                bound = [a or b for a, b in zip(bound, masks[expected])]
            self.assertIsNone(order.choose(remaining, bound))

    def test_stable_distinct(self):
        rng = Random(19)
        for width in range(4):
            for n in range(25):
                keys = tuple(tuple(rng.randrange(3) for _ in range(width)) for _ in range(n))
                reps, owners = distinct(keys, width)
                expected = tuple(dict.fromkeys(keys))
                self.assertEqual(tuple(keys[i] for i in reps), expected)
                self.assertEqual(tuple(expected[i] for i in owners), keys)
                self.assertEqual(reps, tuple(keys.index(k) for k in expected))

    def test_streaming_equality_join(self):
        rng = Random(23)
        for width in range(4):
            for n, m in product(range(7), repeat=2):
                left = tuple(tuple(rng.randrange(3) for _ in range(width)) for _ in range(n))
                right = tuple(tuple(rng.randrange(3) for _ in range(width)) for _ in range(m))
                a = tuple(bool(rng.randrange(2)) for _ in left)
                b = tuple(bool(rng.randrange(2)) for _ in right)
                index = EqualityIndex(right, width, b)
                probe = index.probe(left, a)
                expected = tuple((i, j) for i in range(n) for j in range(m)
                                 if a[i] and b[j] and left[i] == right[j])
                self.assertEqual(probe.exists(), tuple(int(any(i == k for k, _ in expected))
                                                      for i in range(n)))
                for limit in (1, 2, 7, 100):
                    batches = tuple(probe.batches(limit))
                    self.assertTrue(all(0 < len(x) <= limit and len(x) == len(y)
                                        for x, y in batches))
                    self.assertEqual(tuple(pair for x, y in batches for pair in zip(x, y)),
                                     expected)
