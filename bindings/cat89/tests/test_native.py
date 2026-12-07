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

    def test_bulk_values_and_cached_endpoints(self):
        c = FinSet()
        for n, m in ((0, 0), (0, 2), (129, 2), (129, 7)):
            values = tuple(i % m for i in range(n))
            f = c.function(c.ordinal(n), c.ordinal(m), values)
            self.assertEqual(f.values(), values)
            self.assertEqual(tuple(f(i) for i in range(n)), values)
            self.assertIs(f.values(), f.values())
            self.assertIs(f.dom, f.dom)
            self.assertIs(f.cod, f.cod)
        self.assertEqual(c.identity(c.ordinal(129)).values(), tuple(range(129)))
        with self.assertRaises(ValueError):
            c.function(c.ordinal(2), c.ordinal(2), [0, 2])
        with self.assertRaises(ValueError):
            c.function(c.ordinal(1), c.ordinal(2), [True])

    def test_reused_pullback_provider(self):
        c = FinSet()
        a, b = c.ordinal(3), c.ordinal(2)
        f = c.function(a, b, [0, 1, 0])
        g = c.function(a, b, [0, 0, 1])
        first = c.pullback(f, g)
        second = c.pullback(f, g)
        third = c.pullback(f, c.identity(b))
        self.assertEqual(first.apex.cardinality, 5)
        self.assertEqual(second.apex.cardinality, 5)
        self.assertEqual(third.apex.cardinality, 3)
        self.assertTrue((f @ first.leg(0)).equal(g @ first.leg(1)))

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

    def test_family_reachability(self):
        c = FinSet()
        edges, vertices, families = c.ordinal(3), c.ordinal(3), c.ordinal(2)
        source = c.function(edges, vertices, (0, 1, 0))
        target = c.function(edges, vertices, (1, 2, 2))
        solver = c.reachability(families, source, target)
        logic = c.logic()
        seeds = logic.characteristic([False, False, True, True, False, False])
        for mask, expected in (
            ([True, True, True], (1, 1, 0, 0, None, None)),
            ([True, True, False], (2, 1, 0, 0, None, None)),
            ([False, True, False], (None, 1, 0, 0, None, None)),
            ([True, True, True], (1, 1, 0, 0, None, None)),
        ):
            self.assertEqual(solver.distances(seeds, logic.characteristic(mask)), expected)

    def test_free_category_indexed_history(self):
        c = FreeCategory()
        previous = c.vertex(("world", 0))
        for i in range(1, 2049):
            edge = c.edge(("world", i - 1), ("world", i), key="step")
            self.assertTrue(edge.dom.same(previous))
            previous = edge.cod
        self.assertTrue(previous.same(c.vertex(("world", 2048))))
        self.assertEqual(c.graph_size(), {"vertices": 2049, "edges": 2048})
        c.edge(("world", 0), ("world", 1), key="step")
        self.assertEqual(c.graph_size(), {"vertices": 2049, "edges": 2048})
        c.edge(("world", 0), ("world", 1), key="other")
        self.assertEqual(c.graph_size(), {"vertices": 2049, "edges": 2049})
        self.assertFalse(c.vertex(("world", 0)).same(
            FreeCategory().vertex(("world", 0))))

    def test_free_category(self):
        c = FreeCategory()
        f = c.edge("a", "b")
        g = c.edge("b", "c")
        h = g @ f
        self.assertTrue(h.dom.same(c.vertex("a")))
        self.assertTrue(h.cod.same(c.vertex("c")))


if __name__ == "__main__":
    unittest.main()
