import gc
import unittest

from cat89 import FinSet, FreeCategory, SpanCategory, BudgetExhausted


class NativeTests(unittest.TestCase):
    def test_functions_pullback_and_logic(self):
        c = FinSet()
        a, b = c.ordinal(3), c.ordinal(2)
        f = c.function(a, b, [0, 1, 0])
        g = c.identity(b)
        self.assertTrue((g @ f).equal(f))
        pb = c.pullback(f, g)
        self.assertEqual(pb.apex.cardinality, 3)
        self.assertTrue((f @ pb.leg(0)).equal(g @ pb.leg(1)))
        logic = c.logic()
        p = logic.characteristic([True, False, False])
        self.assertEqual(logic.exists(f, p).values(), (1, 0))
        self.assertEqual(logic.forall(f, p).values(), (0, 0))
        self.assertEqual(c.cartesian().tensor(a, b).cardinality, 6)

    def test_fixpoint_and_span(self):
        c = FinSet()
        logic = c.logic()
        p = logic.bottom(c.ordinal(2))
        q = logic.top(c.ordinal(2))
        with self.assertRaises(BudgetExhausted):
            c.fixed_point(p, lambda _: q, 1)
        value, steps = c.fixed_point(p, lambda _: q, 2)
        self.assertEqual(steps, 2)
        self.assertTrue(value.equal(q))
        s = SpanCategory(c)
        r = s.span(c.function(c.ordinal(2), c.ordinal(1), [0, 0]),
                   c.function(c.ordinal(2), c.ordinal(1), [0, 0]))
        self.assertEqual(s.multiplicity(r @ r, 0, 0), 4)

    def test_lifetime_and_foreign_handles(self):
        c = FinSet()
        a = c.ordinal(2)
        with self.assertRaises(ValueError):
            FinSet().identity(a)
        f = c.identity(a)
        del c, a
        gc.collect()
        self.assertEqual(f.values(), (0, 1))

    def test_free_category(self):
        c = FreeCategory()
        f = c.edge("a", "b")
        g = c.edge("b", "c")
        h = g @ f
        self.assertTrue(h.dom.same(c.vertex("a")))
        self.assertTrue(h.cod.same(c.vertex("c")))


if __name__ == "__main__":
    unittest.main()
