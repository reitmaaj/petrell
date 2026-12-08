import unittest
from random import Random

from petrell.categorical import Game, SpecificationError, compile_specification
from petrell.categorical.presentation import make_frame


def raw():
    return {
        "types": {"Agent": ["a", "b"], "Place": ["x", "y", "unknown"]},
        "fields": {
            "location": {"args": ["Agent"], "returns": "Place",
                         "initial": ["x", "x"]},
            "report": {"args": ["Agent", "Agent"], "returns": "Place",
                       "initial": ["unknown"] * 4, "visibility": "private"}
        },
        "refresh": {"report": {
            "params": {"observer": "Agent", "subject": "Agent"},
            "when": ["or", ["eq", ["var", "observer"], ["var", "subject"]],
                     ["eq", ["get", "location", ["var", "observer"]],
                      ["get", "location", ["var", "subject"]]]],
            "value": ["get", "location", ["var", "subject"]]
        }},
        "decisions": {"move": {
            "params": {"a": "Agent", "to": "Place"}, "by": "a",
            "requires": ["not", ["eq", ["var", "to"], ["const", "Place", "unknown"]]],
            "outcomes": {"moved": {"reveal": True,
                "audience": ["eq", ["var", "observer"], ["var", "a"]],
                "effects": [{"field": "location", "at": [["var", "a"]],
                             "value": ["var", "to"]}]}}
        }}
    }


class IntelligenceTests(unittest.TestCase):
    def test_last_known_and_branching(self):
        game = Game.compile(raw())
        initial = game.initial_state()
        choice = next(d for d in game.decisions(initial, "b")
                      if dict(d.arguments)["to"] == "y")
        state, event = game.execute(initial, choice, rng=Random(1))
        self.assertIn('report("a","b","x")', game.observe(state, "a").facts)
        self.assertIn('report("b","b","y")', game.observe(state, "b").facts)
        self.assertEqual(event.visible_to("a"), ())
        self.assertNotIn("location(", str(make_frame(game.observe(state, "a"),
                                                     events=(event,)).payload()))
        self.assertIn('report("b","b","x")', game.observe(initial, "b").facts)

    def test_managed_memory_cannot_be_written_by_decision(self):
        spec = raw()
        spec["decisions"]["move"]["outcomes"]["moved"]["effects"].append(
            {"field": "report", "at": [["var", "a"], ["var", "a"]],
             "value": ["var", "to"]})
        with self.assertRaises(SpecificationError):
            compile_specification(spec)
