import unittest

from petrell.categorical.schema import compile_specification, SpecificationError


def base():
    return {
        "types": {"Agent": ["alice", "bob"], "Place": ["a", "b"]},
        "fields": {
            "location": {"args": ["Agent"], "returns": "Place",
                         "initial": ["a", "b"], "visibility": "private"},
            "secret": {"args": [], "returns": "Bool", "initial": [True]},
        },
        "decisions": {"move": {
            "params": {"actor": "Agent", "to": "Place"}, "by": "actor",
            "outcomes": {"moved": {"effects": [
                {"field": "location", "at": [["var", "actor"]],
                 "value": ["var", "to"]}]}}
        }}
    }


class SchemaTests(unittest.TestCase):
    def test_nominal_types_and_hidden_guard(self):
        raw = base()
        raw["decisions"]["move"]["requires"] = ["get", "secret"]
        with self.assertRaises(SpecificationError):
            compile_specification(raw)
        raw["decisions"]["move"]["requires"] = ["eq", ["var", "actor"], ["var", "to"]]
        with self.assertRaises(SpecificationError):
            compile_specification(raw)

    def test_private_guard(self):
        raw = base()
        raw["decisions"]["move"]["requires"] = [
            "not", ["eq", ["get", "location", ["var", "actor"]], ["var", "to"]]]
        self.assertEqual(len(compile_specification(raw).rules), 1)
        raw["decisions"]["move"]["requires"] = [
            "eq", ["get", "location", ["const", "Agent", "bob"]], ["var", "to"]]
        with self.assertRaises(SpecificationError):
            compile_specification(raw)

    def test_recursive_negation(self):
        raw = base()
        raw["predicates"] = {"p": {"params": {}, "body": ["not", ["pred", "p"]]}}
        with self.assertRaises(SpecificationError):
            compile_specification(raw)


if __name__ == "__main__":
    unittest.main()
