import json
from pathlib import Path
from random import Random
import unittest

from petrell.categorical import Game
from petrell.categorical.replay import replay

ROOT = Path(__file__).resolve().parents[2] / "examples" / "categorical" / "cynoscephalae"


def load(path):
    return json.loads((ROOT / path).read_text())


class CynoscephalaeTests(unittest.TestCase):
    def test_commander_and_observations(self):
        game = Game.compile(load("game.json"))
        s = game.initial_state()
        self.assertEqual(game.decisions(s, "macedon"), ())
        menu = game.decisions(s, "rome")
        self.assertTrue(menu)
        self.assertTrue(all(d.actor == "rome" for d in menu))
        self.assertFalse(any(f.startswith("grade(") for f in game.observe(s, "rome").facts))
        self.assertTrue(any(f.startswith("route(") for f in game.observe(s, "rome").facts))
        choice = game.autonomous_choice(s, menu, rng=Random(7))
        after, event = game.execute(s, choice, rng=Random(7))
        self.assertTrue(event.visible_to("macedon"))
        self.assertEqual(game.decisions(after, "rome"), ())
        self.assertTrue(game.decisions(after, "macedon"))

    def test_checked_battle(self):
        game = Game.compile(load("game.json"))
        script = load("runthroughs/roman_victory.json")
        result = replay(game, script)
        self.assertEqual(len(result.events), len(script["steps"]))
        self.assertTrue(game.finished(result.state))
        self.assertIn('victory("rome")', game.observe(result.state, "rome").facts)
        self.assertNotIn('victory("macedon")', game.observe(result.state, "rome").facts)
        self.assertTrue(any(e.command.actor == "macedon" for e in result.events))
        path = result.events[0].arrow
        for event in result.events[1:]:
            path = event.arrow @ path
        self.assertTrue(path.cod.same(game.paths.vertex(result.state.values)))
