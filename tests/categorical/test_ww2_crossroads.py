import json
from pathlib import Path
from random import Random
import unittest

from petrell.categorical import Game
from petrell.categorical.replay import replay

ROOT = Path(__file__).resolve().parents[2] / "examples" / "categorical" / "ww2_crossroads"


def load(path):
    return json.loads((ROOT / path).read_text())


class CrossroadsTests(unittest.TestCase):
    def test_standing_orders_are_not_movements(self):
        game = Game.compile(load("game.json"))
        state = game.initial_state()
        choice = next(d for d in game.decisions(state, "allied")
                      if d.name == "advance_to" and dict(d.arguments) ==
                      {"a": "allied", "u": "a_reserve", "to": "hill"})
        state, event = game.execute(state, choice, rng=Random(7))
        facts = game.observe(state, "allied").facts
        self.assertIn('position("a_reserve","allied_reserve")', facts)
        self.assertIn('mission("a_reserve","active")', facts)
        self.assertIn('destination("a_reserve","hill")', facts)
        self.assertEqual(game.decisions(state, "allied"), ())
        self.assertTrue(event.visible_to("german"))

    def test_checked_campaign(self):
        game = Game.compile(load("game.json"))
        script = load("runthroughs/standing_orders.json")
        result = replay(game, script)
        self.assertTrue(game.finished(result.state))
        self.assertEqual(len(result.events), len(script["steps"]))
        self.assertTrue(any(e.command.actor == "a_reserve" and
                            e.command.name == "march" for e in result.events))
        self.assertTrue(any(e.command.name == "wait" and
                            e.command.actor == "allied" for e in result.events))
        for event in result.events:
            if event.command.actor not in ("allied", "german"):
                self.assertNotIn(event.command.name,
                                 ("advance_to", "defend_here", "withdraw_to_rear",
                                  "cancel_order"))
