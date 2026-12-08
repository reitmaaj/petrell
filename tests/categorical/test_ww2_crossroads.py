import json
from pathlib import Path
from random import Random
import unittest

from petrell.categorical import Game
from petrell.categorical.presentation import make_frame
from petrell.categorical.replay import replay

ROOT = Path(__file__).resolve().parents[2] / "examples" / "categorical" / "ww2_crossroads"


def load(path):
    return json.loads((ROOT / path).read_text())


def fact(field, observer, unit, value):
    return field + "(" + ",".join(json.dumps(x) for x in
                                  (observer, unit, value)) + ")"


class CrossroadsTests(unittest.TestCase):
    def assert_enemy_orders_hidden(self, game, state, observer, enemy_prefix):
        observed = game.observe(state, observer).facts
        for unit in game.spec.types["Unit"]:
            if unit.startswith(enemy_prefix):
                for field in ("standing_order", "destination", "mission",
                              "blocked", "rallied"):
                    self.assertIn(fact("report_" + field, observer, unit, "unknown"),
                                  observed)
        self.assertFalse(any(f.startswith(("position(", "standing_order(",
                                           "mission(", "objective_held("))
                             for f in observed))

    def test_standing_orders_are_not_movements(self):
        game = Game.compile(load("game.json"))
        state = game.initial_state()
        choice = next(d for d in game.decisions(state, "allied")
                      if d.name == "advance_to" and dict(d.arguments) ==
                      {"a": "allied", "u": "a_reserve", "to": "hill"})
        state, event = game.execute(state, choice, rng=Random(7))
        facts = game.observe(state, "allied").facts
        self.assertIn(fact("report_position", "allied", "a_reserve", "allied_reserve"), facts)
        self.assertIn(fact("report_mission", "allied", "a_reserve", "active"), facts)
        self.assertIn(fact("report_destination", "allied", "a_reserve", "hill"), facts)
        self.assertEqual(game.decisions(state, "allied"), ())
        self.assertFalse(event.visible_to("german"))
        self.assertTrue(event.visible_to("a_rifles"))
        frame = make_frame(game.observe(state, "german"), events=(event,))
        self.assertEqual(frame.derived, ())

    def test_hidden_enemy_order_does_not_change_player_menu(self):
        raw = load("game.json")
        other = load("game.json")
        i = raw["types"]["Unit"].index("g_rifles")
        other["fields"]["destination"]["initial"][i] = "bridge"
        first, second = Game.compile(raw), Game.compile(other)
        a, b = first.initial_state(), second.initial_state()
        self.assertEqual(first.observe(a, "allied").facts,
                         second.observe(b, "allied").facts)
        menus = [g.decisions(s, "allied") for g, s in ((first, a), (second, b))]
        self.assertEqual([d.symbolic for d in menus[0]], [d.symbolic for d in menus[1]])
        choices = [g.autonomous_choice(s, m, rng=Random(7)).symbolic
                   for g, s, m in ((first, a, menus[0]), (second, b, menus[1]))]
        self.assertEqual(*choices)
        self.assertNotEqual(first.observe(a, "german").facts,
                            second.observe(b, "german").facts)

    def test_checked_campaign(self):
        game = Game.compile(load("game.json"))
        script = load("runthroughs/standing_orders.json")
        seen = []

        def observe(step):
            self.assertEqual(step.after.actor, "allied")
            if step.event.command.actor.startswith("g_") or step.event.command.actor == "german":
                self.assertEqual(step.event.visible_to("allied"), ())
            seen.append(step)

        result = replay(game, script, viewer="allied", on_step=observe)
        self.assertTrue(game.finished(result.state))
        self.assertEqual(len(result.events), len(script["steps"]))
        self.assert_enemy_orders_hidden(game, result.state, "allied", "g_")
        self.assert_enemy_orders_hidden(game, result.state, "german", "a_")
        reserve = [e for e in result.events if e.command.actor == "a_reserve"]
        self.assertEqual([e.outcome for e in reserve[:3]],
                         ["progressed","progressed","arrived"])
        self.assertTrue(any(e.command.name == "wait" and e.command.actor == "allied"
                            for e in result.events))
        # A known position survives loss of contact without becoming current.
        stale = {"step":26,"u":"g_armour","last":"station","cycle":"2"}
        if stale is not None:
            obs = seen[stale["step"] - 1].after.facts
            self.assertIn(fact("report_contact", "allied", stale["u"], False), obs)
            self.assertIn(fact("report_position", "allied", stale["u"], stale["last"]), obs)
            self.assertIn(fact("report_last_seen", "allied", stale["u"], stale["cycle"]), obs)

    def test_initial_enemy_information_is_not_omniscient(self):
        game = Game.compile(load("game.json"))
        s = game.initial_state()
        self.assert_enemy_orders_hidden(game, s, "allied", "g_")
        self.assert_enemy_orders_hidden(game, s, "german", "a_")
        facts = game.observe(s, "allied").facts
        self.assertTrue(any(f.startswith('report_position("allied","g_') and
                            f.endswith(',"unknown")') for f in facts))
