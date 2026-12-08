import unittest
from itertools import product

from cat89 import FinSet
from petrell.categorical import compile_specification, SpecificationError
from petrell.categorical.query import Evaluator, ReferenceEvaluator, InferencePlan


def fixture():
    return {
        "types": {"Agent": ["a"], "Vertex": ["x", "y", "z"],
                  "Edge": ["xy", "yz", "xz"], "Family": ["a", "b"],
                  "Distance": ["0", "1", "2", "unreachable"]},
        "fields": {
            "source": {"args": ["Edge"], "returns": "Vertex", "initial": ["x", "y", "x"],
                       "visibility": "public", "mutable": False},
            "target": {"args": ["Edge"], "returns": "Vertex", "initial": ["y", "z", "z"],
                       "visibility": "public", "mutable": False},
            "seed": {"args": ["Family"], "returns": "Vertex", "initial": ["z", "x"],
                     "visibility": "public", "mutable": False},
            "open": {"args": ["Edge"], "returns": "Bool", "initial": [True, True, True],
                     "visibility": "public"}},
        "paths": {"rank": {"source": "source", "target": "target", "seed": "seed",
                           "enabled": "open", "distance": "Distance"}},
        "predicates": {
            "via_rank": {"params": {"f": "Family", "v": "Vertex"},
                         "body": ["not", ["eq", ["get", "rank", ["var", "f"], ["var", "v"]],
                                          ["const", "Distance", "unreachable"]]]},
            "recursive": {"params": {"f": "Family", "v": "Vertex"},
                          "body": ["or", ["eq", ["get", "seed", ["var", "f"]], ["var", "v"]],
                                   ["exists", "e", "Edge", ["and", ["get", "open", ["var", "e"]],
                                     ["eq", ["get", "source", ["var", "e"]], ["var", "v"]],
                                     ["pred", "recursive", ["var", "f"], ["get", "target", ["var", "e"]]]]]]}},
        "decisions": {},
    }


class PathRanksTests(unittest.TestCase):
    def test_all_masks_and_branching(self):
        spec = compile_specification(fixture())
        c = FinSet()
        plan = InferencePlan(spec, c)
        values = tuple(f.initial for f in spec.fields)
        previous = None
        for mask in list(product(range(2), repeat=3)) * 2:
            current = values[:-1] + (mask,)
            e = Evaluator(spec, c, current, plan=plan, previous=previous)
            r = ReferenceEvaluator(spec, c, current)
            self.assertEqual(e.tables["rank"][1].values(), r.tables["rank"][1].values())
            self.assertEqual(e.derived["via_rank"][1].values(),
                             r.derived["recursive"][1].values())
            self.assertEqual(e.derived["recursive"][1].values(),
                             r.derived["recursive"][1].values())
            previous = e
        same = Evaluator(spec, c, previous.values, plan=plan, previous=previous)
        self.assertIs(same.tables["rank"][1], previous.tables["rank"][1])

    def test_path_is_not_mutable_or_hidden(self):
        raw = fixture()
        raw["fields"]["open"]["visibility"] = "hidden"
        with self.assertRaises(SpecificationError):
            compile_specification(raw)
        raw = fixture()
        raw["fields"]["source"]["mutable"] = True
        with self.assertRaises(SpecificationError):
            compile_specification(raw)
        raw = fixture()
        raw["types"]["Distance"] = ["0", "1", "unreachable"]
        with self.assertRaises(SpecificationError):
            compile_specification(raw)
