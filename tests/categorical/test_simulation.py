import unittest

from petrell.categorical import Game
from petrell.categorical.simulation import simulate


def spec():
    return {
        "types": {"Agent": ["a"], "Day": ["0", "1", "2"]},
        "fields": {
            "turn": {"args": [], "returns": "Agent", "initial": ["a"], "visibility": "public"},
            "day": {"args": [], "returns": "Day", "initial": ["0"], "visibility": "public"},
            "next": {"args": ["Day"], "returns": "Day", "initial": ["1", "2", "2"],
                     "mutable": False, "visibility": "public"},
        },
        "controller": ["get", "turn"],
        "terminal": ["eq", ["get", "day"], ["const", "Day", "2"]],
        "decisions": {"advance": {"params": {"a": "Agent"}, "by": "a",
            "outcomes": {"advanced": {"effects": [
                {"field": "day", "at": [], "value": ["get", "next", ["get", "day"]]}]}}}}
    }


class SimulationTests(unittest.TestCase):
    def test_deterministic_metrics_and_budget(self):
        events = []
        state, report = simulate(Game.compile(spec()), rounds=5, seed=7, on_step=events.append)
        _, again = simulate(Game.compile(spec()), rounds=5, seed=7)
        self.assertEqual(state.revision, 2)
        self.assertTrue(report["finished"])
        self.assertEqual(report["final_digest"], again["final_digest"])
        self.assertEqual(report["commands"], {"advance": 2})
        self.assertEqual(report["history"], {"vertices": 3, "edges": 2})
        self.assertEqual(len(events), 2)
        _, short = simulate(Game.compile(spec()), rounds=1)
        self.assertFalse(short["finished"])
