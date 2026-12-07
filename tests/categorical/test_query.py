import unittest

from cat89 import FinSet
from petrell.categorical.schema import compile_specification
from petrell.categorical.query import Evaluator


class QueryTests(unittest.TestCase):
    def test_recursive_transitive_closure(self):
        raw = {
            "types": {"Agent": ["a"], "Place": ["a", "b", "c"]},
            "fields": {"edge": {"args": ["Place", "Place"], "returns": "Bool",
                               "initial": [False, True, False, False, False, True,
                                           False, False, False],
                               "mutable": False, "visibility": "public"}},
            "predicates": {"reach": {"params": {"x": "Place", "y": "Place"},
                "body": ["or", ["get", "edge", ["var", "x"], ["var", "y"]],
                         ["exists", "z", "Place", ["and",
                             ["pred", "reach", ["var", "x"], ["var", "z"]],
                             ["get", "edge", ["var", "z"], ["var", "y"]]]]]}},
            "decisions": {}
        }
        spec = compile_specification(raw)
        e = Evaluator(spec, FinSet(), tuple(f.initial for f in spec.fields))
        self.assertEqual(e.derived["reach"][1].values(),
                         (0, 1, 1, 0, 0, 1, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
