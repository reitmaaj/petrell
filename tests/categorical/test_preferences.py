import unittest
from random import Random

from petrell.categorical import Game, SpecificationError, compile_specification
from petrell.categorical.replay import replay


def raw():
    return {
        "types": {"Agent": ["a"], "Place": ["x", "y"]},
        "fields": {
            "position": {"args": [], "returns": "Place", "initial": ["x"],
                         "visibility": "public"},
            "secret": {"args": [], "returns": "Bool", "initial": [True]},
            "map": {"args": ["Place"], "returns": "Bool", "initial": [True, False],
                    "visibility": "public", "mutable": False, "observe": False}
        },
        "decisions": {
            "move": {"params": {"a": "Agent", "to": "Place"}, "by": "a",
                     "preferences": [{"when": ["eq", ["var", "to"], ["const", "Place", "y"]],
                                      "weight": 4}],
                     "outcomes": {"moved": {"effects": [
                         {"field": "position", "at": [], "value": ["var", "to"]}]}}}
        }
    }


class PreferenceTests(unittest.TestCase):
    def test_policy_and_autonomous_replay(self):
        game = Game.compile(raw())
        state = game.initial_state()
        menu = game.decisions(state, "a")
        self.assertEqual(len(menu), 2)
        choice = game.autonomous_choice(state, menu, rng=Random(0))
        self.assertEqual(dict(choice.arguments)["to"], "y")
        self.assertFalse(any(f.startswith("map(") for f in game.observe(state, "a").facts))
        result = replay(game, {"seed": 0, "finished": False, "steps": [
            {"actor": "a", "auto": True, "outcome": "moved",
             "present": ['position("y")']}]})
        self.assertEqual(result.events[0].command.symbolic, choice.symbolic)

    def test_reject_hidden_policy_and_mutable_omission(self):
        spec = raw()
        spec["decisions"]["move"]["preferences"][0]["when"] = ["get", "secret"]
        with self.assertRaises(SpecificationError):
            compile_specification(spec)
        spec = raw()
        spec["fields"]["position"]["observe"] = False
        with self.assertRaises(SpecificationError):
            compile_specification(spec)
