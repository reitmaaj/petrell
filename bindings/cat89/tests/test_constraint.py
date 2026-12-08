"""Contract and differential tests for the libcat89 CSP binding."""
import itertools
import unittest

from cat89 import ConstraintProblem, DomainError, NotSupported, has_z3


class ConstraintTests(unittest.TestCase):
    def backends(self):
        return ("native", "z3") if has_z3() else ("native",)

    def test_equal_unequal_and_table(self):
        problem = ConstraintProblem()
        a, b, c = (problem.variable(3) for _ in range(3))
        self.assertEqual((a, b, c), (0, 1, 2))
        problem.equal(a, c)
        problem.unequal(a, b)
        problem.table((a, b), [(1, 2)])
        for solver in self.backends():
            with self.subTest(solver=solver):
                solution = problem.solve(solver=solver)
                self.assertEqual(solution.status, "sat")
                self.assertEqual(solution.assignment, (1, 2, 1))
                self.assertTrue(problem.validate(solution.assignment))
                self.assertFalse(problem.validate((1, 1, 1)))
        problem.equal(a, b)
        for solver in self.backends():
            solution = problem.solve(solver=solver)
            self.assertEqual(solution.status, "unsat")
            self.assertIsNone(solution.assignment)

    def test_empty_domains_and_nullary_constraints(self):
        for solver in self.backends():
            with self.subTest(solver=solver):
                p = ConstraintProblem()
                p.table((), [()])
                self.assertEqual(p.solve(solver=solver).assignment, ())
                p.table((), [])
                self.assertEqual(p.solve(solver=solver).status, "unsat")
                p = ConstraintProblem()
                p.variable(0)
                self.assertEqual(p.solve(solver=solver).status, "unsat")

    def test_unknown_not_unsat(self):
        p = ConstraintProblem()
        a = p.variable(10)
        p.table((a,), [(9,)])
        limited = p.solve(work_limit=1)
        self.assertEqual(limited.status, "unknown")
        self.assertIsNone(limited.assignment)
        self.assertEqual(p.solve().assignment, (9,))
        with self.assertRaises(NotSupported):
            p.solve(timeout_ms=1)
        if not has_z3():
            with self.assertRaises(NotSupported):
                p.solve(solver="z3")

    def test_validation_and_failed_mutations(self):
        p = ConstraintProblem()
        a = p.variable(2)
        with self.assertRaises(ValueError):
            p.variable(True)
        with self.assertRaises(ValueError):
            p.table((a,), [(0, 1)])
        with self.assertRaises(DomainError):
            p.table((a,), [(2,)])
        with self.assertRaises(ValueError):
            p.equal(a, 2)
        self.assertEqual(p.variable_count, 1)
        self.assertFalse(p.validate((2,)))
        with self.assertRaises(ValueError):
            p.validate(())
        self.assertEqual(p.solve().status, "sat")

    def test_exhaustive_small_relations(self):
        universe = tuple(itertools.product(range(2), repeat=2))
        for mask in range(1 << len(universe)):
            rows = tuple(row for i, row in enumerate(universe) if mask & (1 << i))
            p = ConstraintProblem()
            a, b = p.variable(2), p.variable(2)
            p.table((a, b), rows)
            p.unequal(a, b)
            expected = {row for row in rows if row[0] != row[1]}
            for solver in self.backends():
                with self.subTest(mask=mask, solver=solver):
                    solution = p.solve(solver=solver)
                    self.assertEqual(solution.status, "sat" if expected else "unsat")
                    if expected:
                        self.assertIn(solution.assignment, expected)
                        self.assertTrue(p.validate(solution.assignment))


if __name__ == "__main__":
    unittest.main()
