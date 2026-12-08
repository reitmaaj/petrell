"""Typed native expression programs: nominal domains, DAGs and reductions."""
from itertools import product
import unittest

from cat89 import DomainError
from cat89.expression import ExpressionProgram, quantify


class ExpressionTests(unittest.TestCase):
    def test_typed_lookup_and_boolean_dag(self):
        # x : A; table : A -> A; (table(x) == x) ? x : table(x)
        p = ExpressionProgram((2, 3, 3), 0, (
            ("input", 1, 0, 0, 0),
            ("lookup", 1, 0, 1, 0),
            ("eq", 0, 1, 2, 0),
            ("if", 1, 3, 3, 0),
        ), (0, 0, 1, 2, 0, 1), (1,), ((1, (1,)),))
        for table in product(range(3), repeat=3):
            self.assertEqual(p.evaluate(((2, 0, 2, 1),), (table,), 4),
                             tuple(table[x] for x in (2, 0, 2, 1)))
        self.assertEqual(p.evaluate(((),), ((0, 1, 2),), 0), ())
        with self.assertRaises(DomainError):
            p.evaluate(((3,),), ((0, 1, 2),), 1)
        with self.assertRaises(DomainError):
            p.evaluate(((1,),), ((0, 3, 2),), 1)
        with self.assertRaises(DomainError):
            p.evaluate(((1,),), ((0, 1),), 1)

    def test_nominal_types_not_cardinalities(self):
        p = ExpressionProgram((2, 3, 3), 0, (
            ("input", 1, 0, 0, 0),
            ("input", 2, 0, 0, 1),
            ("eq", 0, 0, 2, 0),
        ), (0, 1), (1, 2), ())
        with self.assertRaises(DomainError):
            p.evaluate(((0,), (0,)), (), 1)

    def test_boolean_operations_exhaustive(self):
        p = ExpressionProgram((2,), 0, (
            ("input", 0, 0, 0, 0),
            ("input", 0, 0, 0, 1),
            ("not", 0, 0, 1, 0),
            ("and", 0, 1, 2, 0),
            ("or", 0, 3, 2, 0),
        ), (0, 2, 1, 0, 3), (0, 0), ())
        rows = tuple(product(range(2), repeat=2))
        self.assertEqual(p.evaluate(tuple(zip(*rows)), (), len(rows)),
                         tuple(int(a or (not a and b)) for a, b in rows))

    def test_quantification_exhaustive(self):
        for width in range(4):
            for values in product(range(2), repeat=2 * width):
                for universal in (False, True):
                    reduction = all if universal else any
                    expected = tuple(int(reduction(values[i*width:(i+1)*width]))
                                     for i in range(2))
                    self.assertEqual(quantify(values, 2, width, universal=universal),
                                     expected)
        with self.assertRaises(DomainError):
            quantify((0, 2), 1, 2)
        with self.assertRaises(DomainError):
            quantify((0,), 1, 2)
