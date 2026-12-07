import unittest
from copy import deepcopy

from petrell.categorical import compile_specification, SpecificationError
from petrell.categorical.modules import compose_modules


def modules():
    return [
        {"name": "world", "declarations": {
            "types": {"Agent": ["a"], "Mode": ["ready", "done"]},
            "fields": {"mode": {"args": [], "returns": "Mode",
                                 "initial": ["ready"], "visibility": "public"}}}},
        {"name": "action", "requires": {
            "types": ["Agent", "Mode"],
            "fields": {"mode": {"args": [], "returns": "Mode"}}},
         "declarations": {
            "decisions": {"finish": {"params": {"a": "Agent"}, "by": "a",
                "outcomes": {"finished": {"effects": [
                    {"field": "mode", "at": [], "value": ["const", "Mode", "done"]}]}}}},
            "terminal": ["eq", ["get", "mode"], ["const", "Mode", "done"]]}}
    ]


class ModuleTests(unittest.TestCase):
    def test_equivalent_and_independent(self):
        parts = modules()
        raw = compose_modules(parts)
        self.assertEqual(compile_specification({"modules": parts}),
                         compile_specification(raw))
        raw["types"]["Agent"].append("b")
        self.assertEqual(parts[0]["declarations"]["types"]["Agent"], ["a"])

    def test_conflicts_and_imports(self):
        parts = modules()
        with self.assertRaises(SpecificationError):
            compose_modules(parts + [deepcopy(parts[0])])
        duplicate = deepcopy(parts[0])
        duplicate["name"] = "duplicate"
        with self.assertRaises(SpecificationError):
            compose_modules(parts + [duplicate])
        parts[1]["requires"]["fields"]["mode"]["returns"] = "Bool"
        with self.assertRaises(SpecificationError):
            compose_modules(parts)
        parts = modules()
        parts[1]["requires"]["types"].append("Missing")
        with self.assertRaises(SpecificationError):
            compose_modules(parts)

    def test_predicate_imports_and_normal_typechecking(self):
        parts = modules()
        parts[0]["declarations"]["predicates"] = {
            "ready": {"params": {}, "body": ["eq", ["get", "mode"],
                                               ["const", "Mode", "ready"]]}}
        parts[1]["requires"]["predicates"] = {"ready": []}
        parts[1]["declarations"]["decisions"]["finish"]["requires"] = ["pred", "ready"]
        compile_specification({"modules": parts})
        parts[1]["requires"]["predicates"]["ready"] = ["Agent"]
        with self.assertRaises(SpecificationError):
            compile_specification({"modules": parts})
        parts[1]["requires"]["predicates"]["ready"] = []
        parts[1]["declarations"]["decisions"]["finish"]["requires"] = ["pred", "missing"]
        with self.assertRaises(SpecificationError):
            compile_specification({"modules": parts})
