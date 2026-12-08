import unittest

from cat89 import FinSet, DomainError, DuplicateWrite, apply_transition


class TransitionTests(unittest.TestCase):
    def test_simultaneous_updates_and_endpoints(self):
        c = FinSet()
        a, b = c.ordinal(2), c.ordinal(3)
        f = c.function(a, b, (0, 1))
        g = c.function(b, a, (1, 0, 1))
        h, k = apply_transition(c, (f, g), ((1, 0, 0), (0, 1, 2), (0, 0, 1)))
        self.assertEqual(h.values(), (1, 2))
        self.assertEqual(k.values(), (0, 0, 1))
        self.assertEqual(f.values(), (0, 1))
        self.assertEqual(g.values(), (1, 0, 1))
        self.assertTrue(h.dom.same(a))
        self.assertTrue(h.cod.same(b))
        self.assertEqual(apply_transition(c, (f,), ())[0].values(), (0, 1))
        self.assertEqual(apply_transition(c, (), ()), ())

    def test_reject_conflicts_and_invalid_types(self):
        c = FinSet()
        a = c.ordinal(2)
        f = c.identity(a)
        for value in (0, 1):
            with self.assertRaises(DuplicateWrite):
                apply_transition(c, (f,), ((0, 0, 0), (0, 0, value)))
        for write in ((1, 0, 0), (0, 2, 0), (0, 0, 2)):
            with self.assertRaises(DomainError):
                apply_transition(c, (f,), (write,))
        with self.assertRaises(ValueError):
            apply_transition(c, (f,), ((0, 0, True),))
        with self.assertRaises(ValueError):
            apply_transition(FinSet(), (f,), ())
        self.assertEqual(f.values(), (0, 1))

    def test_exhaustive_binary_maps(self):
        from itertools import product
        c = FinSet()
        a = c.ordinal(2)
        for values in product(range(2), repeat=2):
            f = c.function(a, a, values)
            for updates in product((None, 0, 1), repeat=2):
                writes = [(0, i, v) for i, v in enumerate(updates) if v is not None]
                expected = tuple(old if v is None else v for old, v in zip(values, updates))
                for order in (writes, writes[::-1]):
                    self.assertEqual(apply_transition(c, (f,), order)[0].values(), expected)
                self.assertEqual(f.values(), values)
