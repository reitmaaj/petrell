import unittest

from cat89 import FlowArc, NetworkFlow, NotSupported, has_highs


class NetworkFlowTests(unittest.TestCase):
    def test_build_and_optional_solver(self):
        p = NetworkFlow((-2, 0, 2), (
            FlowArc(0, 1, 3, 1), FlowArc(1, 2, 3, 2),
            FlowArc(0, 2, 3, 4)))
        if not has_highs():
            with self.assertRaises(NotSupported):
                p.solve()
        else:
            solution = p.solve()
            self.assertEqual(solution.status, "optimal")
            self.assertAlmostEqual(solution.objective, 6)
            for x, y in zip(solution.flow, (2, 2, 0)):
                self.assertAlmostEqual(x, y)

    def test_invalid_arc(self):
        with self.assertRaises(ValueError):
            NetworkFlow((0,), (FlowArc(0, 1, 3, 1),))
        with self.assertRaises(ValueError):
            NetworkFlow((0,), (FlowArc(0, 0, -1, 1),))

    @unittest.skipUnless(has_highs(), "optional HiGHS provider")
    def test_infeasible(self):
        p = NetworkFlow((-2, 2), (FlowArc(0, 1, 1, 1),))
        self.assertEqual(p.solve().status, "infeasible")
