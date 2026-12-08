"""Differential checks for physical finite-map evaluation and indexed joins."""
from collections import Counter
from dataclasses import replace
from random import Random
import unittest

from cat89 import FinSet
from petrell.categorical.query import Evaluator, ReferenceEvaluator, InferencePlan
from petrell.categorical.schema import compile_specification


def var(v):
    return ["var", v]


def get(field, *args):
    return ["get", field, *args]


def equal(a, b):
    return ["eq", a, b]


def fixture():
    x, y = var("x"), var("y")
    keys = [equal(get("left", x), get("right", y)),
            equal(get("left_kind", x), get("right_kind", y))]
    body = ["and", *keys, get("enabled", y), get("eligible", x),
            ["not", get("blocked", x, y)]]
    raw = {
        "types": {"Agent": ["a", "b"], "Left": ["a", "b", "c"],
                  "Right": ["a", "b", "c", "d"], "Key": ["p", "q"], "Empty": []},
        "fields": {
            "left": {"args": ["Left"], "returns": "Key", "initial": ["p", "q", "p"]},
            "right": {"args": ["Right"], "returns": "Key", "initial": ["p", "q", "p", "q"]},
            "left_kind": {"args": ["Left"], "returns": "Bool", "initial": [False, True, True]},
            "right_kind": {"args": ["Right"], "returns": "Bool", "initial": [False, True, True, False]},
            "enabled": {"args": ["Right"], "returns": "Bool", "initial": [True]*4},
            "eligible": {"args": ["Left"], "returns": "Bool", "initial": [True]*3},
            "blocked": {"args": ["Left", "Right"], "returns": "Bool", "initial": [False]*12},
            "at": {"args": ["Agent"], "returns": "Key", "initial": ["p", "q"]},
            "unrelated": {"args": [], "returns": "Bool", "initial": [False]},
        },
        "predicates": {
            "match": {"params": {"x": "Left"}, "body": ["exists", "y", "Right", body]},
            "reversed": {"params": {"x": "Left"}, "body": ["exists", "y", "Right",
                ["and", equal(get("right", y), get("left", x)),
                 get("enabled", y), get("eligible", x)]]},
            "universal": {"params": {"x": "Left"}, "body": ["forall", "y", "Right",
                ["or", ["not", get("enabled", y)], get("blocked", x, y)]]},
            "empty_exists": {"params": {"x": "Left"}, "body":
                ["exists", "y", "Empty", ["const", "Bool", True]]},
            "empty_forall": {"params": {"x": "Left"}, "body":
                ["forall", "y", "Empty", ["const", "Bool", False]]},
            "empty_rows": {"params": {"x": "Empty"}, "body": ["const", "Bool", True]},
            "nested": {"params": {"x": "Left"}, "body": ["exists", "y", "Right",
                ["and", keys[0], ["exists", "z", "Right",
                    ["and", equal(get("right", y), get("right", var("z"))),
                     ["not", get("blocked", x, var("z"))]]]]]},
        },
        "invariants": {
            "all_match": ["forall", "x", "Left", ["pred", "match", x]],
            "enabled": ["exists", "y", "Right", get("enabled", y)],
        },
        "observations": {"where": get("at", var("self"))},
        "decisions": {
            "test": {"params": {"a": "Agent", "x": "Left"}, "by": "a",
                     "requires": ["exists", "y", "Right", ["and",
                         equal(["obs", "where"], get("right", y)),
                         ["not", get("blocked", x, y)]]],
                     "outcomes": {"ok": {"effects": []}}},
        },
    }
    for field in raw["fields"].values():
        field["visibility"] = "public"
    return compile_specification(raw)


class PhysicalPlanTests(unittest.TestCase):
    def test_random_worlds_and_actor_projections(self):
        spec, category = fixture(), FinSet()
        plan = InferencePlan(spec, category)
        plan.metrics = Counter()
        rng = Random(31)
        previous = None
        initial = tuple(f.initial for f in spec.fields)
        for i in range(60):
            values = tuple(tuple(rng.randrange(spec.size(f.returns)) for _ in f.initial)
                           if i % 4 else initial[j]
                           for j, f in enumerate(spec.fields))
            e = Evaluator(spec, category, values, plan=plan, previous=previous)
            r = ReferenceEvaluator(spec, category, values)
            for name in e.derived:
                self.assertEqual(e.derived[name][1].values(), r.derived[name][1].values(), name)
            for name, expr in spec.invariants.items():
                self.assertEqual(e.invariant(name), r.scalar(expr))
            rule = spec.rules[0]
            rows = r.rows(rule.params)
            self.assertEqual(e.batched_values(rule.guard, rows, rule.by),
                             r.eval(rule.guard, rows, rule.by).values())
            # Duplicate rows and noncanonical order must survive projection.
            repeated = (rows[-1], rows[0], rows[-1], rows[1])
            self.assertEqual(e.batched_values(rule.guard, repeated, rule.by),
                             r.eval(rule.guard, repeated, rule.by).values())
            for row in repeated:
                self.assertEqual(e.scalar(rule.guard, row, rule.by),
                                 r.scalar(rule.guard, row, rule.by))
            previous = e
        self.assertGreater(plan.metrics["indexed_quantifiers"], 0)
        self.assertGreater(plan.metrics["join_index_rows"], 0)
        self.assertGreater(plan.metrics["join_residual_rows"], 0)

    def test_invariant_reuse_and_invalidating_branches(self):
        spec, category = fixture(), FinSet()
        plan = InferencePlan(spec, category)
        plan.metrics = Counter()
        values = tuple(f.initial for f in spec.fields)
        a = Evaluator(spec, category, values, plan=plan)
        before = {k: a.invariant(k) for k in spec.invariants}
        unrelated = list(values)
        unrelated[-1] = (1,)
        b = Evaluator(spec, category, tuple(unrelated), plan=plan, previous=a)
        self.assertEqual(b._invariant_results, before)
        self.assertEqual(plan.metrics["invariants_reused"], 2)
        off = list(unrelated)
        off[4] = (0, 0, 0, 0)
        c = Evaluator(spec, category, tuple(off), plan=plan, previous=b)
        self.assertEqual(c._invariant_results, {})
        self.assertEqual(c.invariant("enabled"), 0)
        self.assertEqual(c.invariant("all_match"), 0)
        d = Evaluator(spec, category, tuple(off[:-1] + [(0,)]), plan=plan, previous=c)
        self.assertEqual(d._invariant_results, {"enabled": 0, "all_match": 0})
        restored = Evaluator(spec, category, values, plan=plan, previous=d)
        self.assertEqual({k: restored.invariant(k) for k in spec.invariants}, before)
        self.assertEqual(a._invariant_results, before)

    def test_sparse_join_with_small_budget_and_residual_batching(self):
        # The complete dense body would use 3*4 rows. Indexed evaluation
        # can retain a much smaller residual fibre instead.
        spec, category = fixture(), FinSet()
        full = tuple(f.initial for f in spec.fields)
        reference = ReferenceEvaluator(spec, category, full)
        e = Evaluator(spec, category, full)
        expr = spec.predicates[0].body
        rows = e.rows(spec.predicates[0].params)
        # Tighten only the physical frame budget after the stored tables
        # and predicate closure were built under their ordinary budget.
        # The fixture has 12 stored cells and is not itself a 4-cell spec.
        e.spec = replace(spec, max_cells=4)
        e._clear_expression_cache()
        self.assertEqual(e.batched_values(expr, rows), reference.eval(expr, rows).values())

    def test_recursive_index_and_recomputed_approximants(self):
        # The witness-only filter depends on the evolving recursive
        # predicate. Reusing the index across LFP passes would be wrong.
        spec = compile_specification({
            "types": {"Agent": ["a"], "Node": ["0", "1", "2", "3"]},
            "fields": {
                "next": {"args": ["Node"], "returns": "Node", "initial": ["1","2","3","3"]},
                "seed": {"args": ["Node"], "returns": "Bool", "initial": [False,False,False,True]},
            },
            "predicates": {"reach": {"params": {"x": "Node"}, "body": ["or",
                get("seed", var("x")), ["exists", "y", "Node", ["and",
                    equal(get("next", var("x")), var("y")), ["pred", "reach", var("y")]]]]}},
            "decisions": {},
        })
        category = FinSet()
        plan = InferencePlan(spec, category)
        plan.metrics = Counter()
        previous = None
        for seed in ((0,0,0,1), (0,0,0,0), (0,1,0,0), (0,0,0,1)):
            values = ((1,2,3,3), seed)
            e = Evaluator(spec, category, values, plan=plan, previous=previous)
            r = ReferenceEvaluator(spec, category, values)
            self.assertEqual(e.derived["reach"][1].values(), r.derived["reach"][1].values())
            previous = e
        self.assertEqual(previous.derived["reach"][1].values(), (1,1,1,1))
        self.assertGreater(plan.metrics["recursive_passes"], 4)

    def test_scalar_subexpressions_share_across_distinct_trees(self):
        spec = fixture()
        e = Evaluator(spec, FinSet(), tuple(f.initial for f in spec.fields))
        from petrell.categorical.schema import Expr
        e.plan.metrics = Counter()
        x = Expr("var", "Left", ("x",))
        first = Expr("get", "Key", ("left", x))
        second = Expr("get", "Key", ("left", Expr("var", "Left", ("x",))))
        self.assertIsNot(first, second)
        self.assertEqual(e.scalar(first, {"x": 0, "a": 0}), 0)
        self.assertEqual(e.scalar(second, {"x": 0, "a": 1}), 0)
        self.assertEqual(e.plan.metrics["scalar_cache_hits"], 1)
        self.assertEqual(e.scalar(second, {"x": 1, "a": 0}), 1)
