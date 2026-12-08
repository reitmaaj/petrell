import unittest
from itertools import product

from cat89 import FinSet
from petrell.categorical.schema import compile_specification
from petrell.categorical.query import Evaluator, ReferenceEvaluator


def spec():
    return compile_specification({
        "types": {"Agent": ["a", "b"], "Place": ["x", "y", "z"],
                  "Empty": []},
        "fields": {
            "at": {"args": ["Agent"], "returns": "Place", "initial": ["x", "z"],
                   "visibility": "public"},
            "open": {"args": ["Place"], "returns": "Bool",
                     "initial": [True, False, True], "visibility": "public"},
        },
        "observations": {"here": ["get", "at", ["var", "self"]]},
        "decisions": {
            "go": {"params": {"from": "Place", "a": "Agent", "to": "Place",
                              "extra": "Bool"}, "by": "a",
                   "requires": ["and",
                       ["eq", ["obs", "here"], ["var", "from"]],
                       ["and", ["get", "open", ["var", "to"]],
                           ["not", ["eq", ["var", "from"], ["var", "to"]]]],
                       ["exists", "other", "Place",
                           ["eq", ["var", "other"], ["var", "to"]]]],
                   "outcomes": {"go": {"effects": []}}},
            "none": {"params": {"a": "Agent", "z": "Empty"}, "by": "a",
                     "outcomes": {"none": {"effects": []}}},
            "any": {"params": {"a": "Agent", "to": "Place"}, "by": "a",
                    "outcomes": {"any": {"effects": []}}},
        },
    })


class CandidatePlanTests(unittest.TestCase):
    def test_exact_canonical_rows(self):
        s, c = spec(), FinSet()
        for positions in product(range(3), repeat=2):
            for mask in product(range(2), repeat=3):
                values = (positions, mask)
                e = Evaluator(s, c, values)
                r = ReferenceEvaluator(s, c, values)
                for rule in s.rules:
                    for fixed in ({}, {"a": 0}, {"a": 1}):
                        rows = r.rows(rule.params, fixed)
                        expected = tuple(row for row, flag in zip(
                            rows, r.eval(rule.guard, rows, rule.by).values()) if flag)
                        actual = e.admissible_rows(rule, fixed)
                        self.assertEqual(actual, expected)
                        for row in actual:
                            self.assertEqual(tuple(row), tuple(k for k, _ in rule.params))

    def test_batch_limit_preserves_scalar_semantics(self):
        from dataclasses import replace
        s, c = replace(spec(), max_cells=4), FinSet()
        e = Evaluator(s, c, ((0, 2), (1, 0, 1)))
        rule = s.rules[0]
        term = rule.guard.args[-1]
        rows = ({"to": 0}, {"to": 1}, {"to": 2})
        self.assertEqual(e.batched_values(term, rows, rule.by), (1, 1, 1))
