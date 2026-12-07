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

    def test_persistence_cancel_failure_and_rout(self):
        raw = load("game.json")
        script = load("runthroughs/standing_orders.json")
        game = Game.compile(raw)
        prefix = {"seed": script["seed"], "finished": False,
                  "steps": script["steps"][:30]}
        result = replay(game, prefix)
        reserve = [e for e in result.events if e.command.actor == "a_reserve"]
        self.assertEqual([e.outcome for e in reserve],
                         ["progressed", "progressed", "arrived"])
        for event in reserve[:2]:
            facts = game.observe(event.after, "allied").facts
            self.assertIn('mission("a_reserve","active")', facts)
            self.assertIn('destination("a_reserve","hill")', facts)
        self.assertIn('mission("a_reserve","completed")',
                      game.observe(reserve[-1].after, "allied").facts)
        failed = next(e for e in result.events if e.outcome == "mission_failed")
        self.assertIn('mission("g_reserve","failed")',
                      game.observe(failed.after, "allied").facts)
        self.assertIn('cohesion("g_rifles","routed")',
                      game.observe(result.state, "allied").facts)
        self.assertIn('mission("g_rifles","failed")',
                      game.observe(result.state, "allied").facts)

        # Branch at the second command phase and cancel the still-active
        # reserve order. Its next autonomous activation must not move it.
        state = result.events[9].after
        rng = Random(7)
        cancel = next(d for d in game.decisions(state, "allied")
                      if d.name == "cancel_order" and
                      dict(d.arguments)["u"] == "a_reserve")
        state, event = game.execute(state, cancel, rng=rng)
        self.assertEqual(event.outcome, "cancelled")
        while game.current_controller(state) != "a_reserve":
            actor = game.current_controller(state)
            choice = game.autonomous_choice(state, game.decisions(state, actor), rng=rng)
            state, _ = game.execute(state, choice, rng=rng)
        choice = game.autonomous_choice(state, game.decisions(state, "a_reserve"), rng=rng)
        self.assertEqual(choice.name, "idle_unit")
        state, _ = game.execute(state, choice, rng=rng)
        facts = game.observe(state, "allied").facts
        self.assertIn('mission("a_reserve","cancelled")', facts)
        self.assertIn('position("a_reserve","allied_rear")', facts)
