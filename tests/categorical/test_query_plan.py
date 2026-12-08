import unittest
from itertools import product

from cat89 import FinSet
from petrell.categorical.query import Evaluator, ReferenceEvaluator, InferencePlan
from petrell.categorical.schema import compile_specification


def fixture():
    # Deliberately reverse dependency order; include mutual recursion,
    # an independent predicate, and a nested quantifier dependency.
    return compile_specification({
        "types": {"Agent": ["a"], "Node": ["x", "y"], "Empty": []},
        "fields": {
            "flag": {"args": [], "returns": "Bool", "initial": [False]},
            "other": {"args": [], "returns": "Bool", "initial": [True]},
            "edge": {"args": ["Node", "Node"], "returns": "Bool",
                     "initial": [False, True, False, False]},
        },
        "predicates": {
            "end": {"params": {}, "body": ["exists", "x", "Node",
                                           ["pred", "p", ["var", "x"]]]},
            "p": {"params": {"x": "Node"}, "body":
                  ["or", ["get", "flag"], ["pred", "q", ["var", "x"]]]},
            "q": {"params": {"x": "Node"}, "body":
                  ["exists", "y", "Node", ["and",
                      ["get", "edge", ["var", "x"], ["var", "y"]],
                      ["pred", "p", ["var", "y"]]]]},
            "independent": {"params": {}, "body": ["get", "other"]},
            "empty": {"params": {"z": "Empty"}, "body": ["get", "flag"]},
            "self_loop": {"params": {}, "body": ["pred", "self_loop"]},
        },
        "decisions": {},
    })


class QueryPlanTests(unittest.TestCase):
    def test_equivalence_and_reuse(self):
        spec, category = fixture(), FinSet()
        plan = InferencePlan(spec, category)
        previous = None
        for flag, other, edge in product(range(2), range(2), product(range(2), repeat=4)):
            values = ((flag,), (other,), edge)
            e = Evaluator(spec, category, values, plan=plan, previous=previous)
            reference = ReferenceEvaluator(spec, category, values)
            self.assertEqual(set(e.derived), set(reference.derived))
            for name in e.derived:
                self.assertEqual(e.derived[name][1].values(),
                                 reference.derived[name][1].values(), name)
            if previous is not None and previous.values[1] == values[1]:
                self.assertIs(e.derived["independent"][1],
                              previous.derived["independent"][1])
                self.assertIs(e.tables["other"][1], previous.tables["other"][1])
            previous = e

    def test_branch_and_deletion(self):
        spec, category = fixture(), FinSet()
        plan = InferencePlan(spec, category)
        old = Evaluator(spec, category, ((1,), (1,), (0, 1, 0, 0)), plan=plan)
        new = Evaluator(spec, category, ((0,), (1,), (0, 1, 0, 0)),
                        plan=plan, previous=old)
        self.assertEqual(old.derived["p"][1].values(), (1, 1))
        self.assertEqual(new.derived["p"][1].values(), (0, 0))
        branch = Evaluator(spec, category, old.values, plan=plan, previous=new)
        self.assertEqual(branch.derived["p"][1].values(), (1, 1))
        self.assertIs(new.derived["independent"][1], old.derived["independent"][1])
        self.assertEqual(new.derived["empty"][1].values(), ())
        self.assertEqual(new.derived["self_loop"][1].values(), (0,))
