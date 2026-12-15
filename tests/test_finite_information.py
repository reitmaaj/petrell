import unittest

from petrell.finite_information import FiniteModel
from petrell.mechanics import Inconclusive, MechanicsError


class FiniteModelTests(unittest.TestCase):
    def setUp(self):
        self.model = FiniteModel(
            ["PreMode", "Key", "PostMode", "PostKey"],
            [["amber", "k1", "opened", "spent"],
             ["blue", "k1", "opened", "spent"],
             ["amber", "k2", "jammed", "spent"],
             ["blue", "k2", "jammed", "spent"]])

    def test_exact_directional_dependency(self):
        m = self.model
        self.assertIsNone(m.check(["Key"], ["PostMode", "PostKey"]))
        self.assertIsNone(m.equivalent(["Key"], ["Key", "PostMode", "PostKey"]))
        self.assertIsNone(m.check([], ["PostKey"]))
        counterexample = m.check(["PostMode"], ["PreMode"])
        self.assertIsNotNone(counterexample)
        a, b = counterexample.first, counterexample.second
        self.assertEqual(a[2], b[2])
        self.assertNotEqual(a[0], b[0])
        self.assertIsNotNone(m.equivalent(["PreMode", "Key"], ["PostMode", "PostKey"]))

    def test_executable_map_and_domain(self):
        table = self.model.realization(["PreMode", "Key"], ["PostKey", "PostMode"])
        self.assertEqual(table[("blue", "k1")], ("spent", "opened"))
        self.assertNotIn(("opened", "spent"), table)
        with self.assertRaises(MechanicsError):
            self.model.realization(["PreMode"], ["PostMode"])

    def test_bounded_discovery(self):
        m = self.model
        self.assertEqual(m.minimal_determinants(["PostMode", "PostKey"],
                                               ["PreMode", "Key"]),
                         (frozenset({"Key"}),))
        self.assertEqual(m.minimal_determinants(["PostKey"], []), (frozenset(),))
        with self.assertRaises(Inconclusive):
            m.minimal_determinants(["PostMode"], ["PreMode", "Key"], max_subsets=1)

    def test_multiple_inclusion_minimal_results(self):
        m = FiniteModel(["A", "B", "C", "T"], [
            ["0", "0", "0", "0"], ["1", "0", "1", "1"],
            ["1", "1", "0", "1"], ["0", "1", "1", "0"]])
        self.assertEqual(m.minimal_determinants(["T"], ["A", "B", "C"]),
                         (frozenset({"A"}), frozenset({"B", "C"})))

    def test_invalid_domain(self):
        for columns, rows in [([], [[]]), (["A", "A"], [["0", "1"]]),
                              (["A"], []), (["A"], [[1]]), (["A"], [[]])]:
            with self.assertRaises(MechanicsError):
                FiniteModel(columns, rows)
        with self.assertRaises(MechanicsError):
            self.model.check(["Unknown"], [])


if __name__ == "__main__":
    unittest.main()
