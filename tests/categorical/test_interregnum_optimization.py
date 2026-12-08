import unittest

from cat89 import FlowArc, FlowSolution
from examples.categorical.interregnum.experiments.optimization import ReliefModel, audit_solution


class ReliefAuditTests(unittest.TestCase):
    def setUp(self):
        self.model = ReliefModel(
            (-2, 0, 2),
            (FlowArc(0, 1, 2, 1, integral=True),
             FlowArc(1, 2, 2, 1, integral=True),
             FlowArc(0, 2, 2, 10, integral=True)),
            (2,), 2)

    def test_delivery(self):
        self.assertEqual(audit_solution(self.model, FlowSolution(
            "optimal", (2, 2, 0), 4)), 0)

    def test_shortage(self):
        self.assertEqual(audit_solution(self.model, FlowSolution(
            "optimal", (1, 1, 1), 12)), 1)

    def test_invalid_claims(self):
        cases = (
            FlowSolution("unknown"),
            FlowSolution("optimal", (2, 2), 4),
            FlowSolution("optimal", (3, 3, 0), 6),
            FlowSolution("optimal", (1, 0, 1), 11),
            FlowSolution("optimal", (0.5, 0.5, 1.5), 16),
            FlowSolution("optimal", (2, 2, 0), 3),
            FlowSolution("optimal", (float("nan"), 2, 0), 4),
        )
        for solution in cases:
            with self.subTest(solution=solution):
                with self.assertRaises(RuntimeError):
                    audit_solution(self.model, solution)
