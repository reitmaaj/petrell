"""Acceptance tests with an independent integer resource-accounting oracle."""
from collections import Counter
import json
from itertools import product
import unittest

from examples.categorical.interregnum.generate import ROOT, configuration, specification
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.replay import replay
from petrell.categorical.simulation import simulate


class World:
    def __init__(self, spec):
        self.spec = spec
        self.fields = {f.name: (i, f) for i, f in enumerate(spec.fields)}

    def get(self, state, name, *args):
        i, field = self.fields[name]
        index = 0
        for typ, value in zip(field.args, args):
            index = index * self.spec.size(typ) + self.spec.encode(typ, value)
        return self.spec.decode(field.returns, state.values[i][index])

    def stock(self, state):
        return {(a, g): int(self.get(state, "stock", a, g))
                for a, g in product(self.spec.types["Agent"], self.spec.types["Commodity"])}

    def audit(self, event):
        before, after = event.before, event.after
        a, command = event.command.actor, event.command.name
        get = self.get
        expected = self.stock(before)
        old_pop = {s: int(get(before, "population", s))
                   for s in self.spec.types["Settlement"]}
        old_hunger = {s: int(get(before, "hunger", s))
                      for s in self.spec.types["Settlement"]}
        if command == "settle_day":
            s = get(before, "agent_settlement", a)
            args = dict(event.command.arguments)
            p, hunger = old_pop[s], old_hunger[s]
            season = get(before, "season", get(before, "day"))
            fertility = get(before, "fertility", s)
            full = (p + 1) // 2
            want = full if args["ration"] == "normal" else (full + 1) // 2
            if p == 0 or fertility == "failed":
                possible = 0
            else:
                possible = full + 1 + {"poor": -1, "normal": 0, "rich": 1}[fertility]
                possible += {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season]
                possible = max(0, possible - (2 if args["allocation"] == "workshop" else 0))
            produced = min(possible, 63 - expected[a, "grain"])
            expected[a, "grain"] += produced
            eaten = min(want, expected[a, "grain"])
            expected[a, "grain"] -= eaten
            g = get(before, "specialty", s)
            craft = (p + 2) // 3 if args["allocation"] == "workshop" else 0
            actual_craft = min(craft, 63 - expected[a, g])
            expected[a, g] += actual_craft
            assert int(get(after, "grain_produced", s)) == produced
            assert int(get(after, "grain_consumed", s)) == eaten
            assert int(get(after, "grain_curtailed", s)) == possible - produced
            assert int(get(after, "craft_produced", s)) == actual_craft
            assert int(get(after, "craft_curtailed", s)) == craft - actual_craft
            fed = eaten == full
            old_hunger[s] = max(0, hunger - 1) if fed else min(3, hunger + 1)
            if not fed and hunger == 3:
                old_pop[s] = max(0, p - 1)
        elif command == "forage":
            z = get(before, "location", a)
            assert get(before, "terrain", z) != "marsh"
            assert expected[a, "grain"] < 63
            expected[a, "grain"] += 1
            assert get(after, "foraged", a) == "1"
        elif command == "donate_grain":
            z = get(before, "location", a)
            s = next(s for s in self.spec.types["Settlement"]
                     if get(before, "settlement_region", s) == z)
            recipient = get(before, "settlement_agent", s)
            assert expected[a, "grain"] > 0 and expected[recipient, "grain"] < 63
            expected[a, "grain"] -= 1
            expected[recipient, "grain"] += 1
        else:
            assert command in ("travel", "rest", "advance_day"), command
        assert self.stock(after) == expected, command
        for s in old_pop:
            assert int(get(after, "population", s)) == old_pop[s]
            assert int(get(after, "hunger", s)) == old_hunger[s]


class InterregnumTests(unittest.TestCase):
    def game(self, **overrides):
        return Game.compile(specification(configuration("miniature", **overrides), phase=1))

    def test_all_configurations_compile_with_default_budget(self):
        for size, n, agents, settlements in (
            ("miniature", 6, 8, 2), ("standard", 48, 64, 12),
            ("large", 144, 192, 36), ("stress", 432, 576, 108),
        ):
            with self.subTest(size=size):
                s = compile_specification(specification(configuration(size), phase=1))
                self.assertEqual(s.size("Region"), n)
                self.assertEqual(s.size("Agent"), agents)
                self.assertEqual(s.size("Settlement"), settlements)
                self.assertEqual(s.size("Commodity"), 6)
                self.assertEqual(len(s.rules), 6)

    def test_checked_branches(self):
        results = []
        for name in ("first_day", "full_rations"):
            game = self.game()
            world = World(game.spec)
            script = json.loads((ROOT / "runthroughs" / (name + ".json")).read_text())
            result = replay(game, script, viewer="alden",
                            on_step=lambda step: world.audit(step.event))
            self.assertEqual(result.state.revision, 7)
            self.assertEqual(world.get(result.state, "day"), "1")
            results.append((world.get(result.state, "hunger", "greyhaven"),
                            world.get(result.state, "location", "mara")))
        self.assertEqual(results, [("1", "r02_01"), ("0", "r01_01")])

    def test_weekly_schedule_and_accounting(self):
        game = self.game()
        world = World(game.spec)
        counts = Counter()

        def audit(event):
            world.audit(event)
            day = int(world.get(event.before, "day"))
            counts[day, event.command.actor] += 1

        state, report = simulate(game, rounds=100, seed=7, on_step=audit)
        self.assertTrue(report["finished"])
        self.assertEqual(report["activations"], 50)
        self.assertEqual(report["commands"]["advance_day"], 7)
        self.assertEqual(report["commands"]["settle_day"], 14)
        self.assertEqual(world.get(state, "day"), "7")
        for day in range(7):
            for actor in game.players:
                self.assertEqual(counts[day, actor],
                                 int(actor != "institution_001" or day == 6))
        reference = ReferenceEvaluator(game.spec, game.category, state.values)
        for name, (_, table) in reference.derived.items():
            self.assertEqual(table.values(), game._evaluator(state).derived[name][1].values())

    def test_crop_failure_is_a_causal_perturbation(self):
        populations = []
        for failures in ([], ["highcourt"]):
            game = self.game(days=14, failed_harvests=failures)
            world = World(game.spec)
            state, report = simulate(game, rounds=120, seed=7, on_step=world.audit)
            self.assertTrue(report["finished"])
            self.assertEqual(world.get(state, "day"), "14")
            populations.append(int(world.get(state, "population", "highcourt")))
        self.assertEqual(populations[0], 6)
        self.assertLess(populations[1], populations[0])

    def test_explicit_curtailment_at_capacity(self):
        raw = specification(configuration("miniature"), modular=False, phase=1)
        # Fill both resources of Highcourt; no implicit overflow is allowed.
        stock = raw["fields"]["stock"]["initial"]
        stock[0], stock[1] = "63", "63"
        game = Game.compile(raw)
        world = World(game.spec)
        state = game.initial_state()
        choice = next(d for d in game.decisions(state, "town_highcourt")
                      if dict(d.arguments)["allocation"] == "workshop" and
                      dict(d.arguments)["ration"] == "normal")
        state, event = game.execute(state, choice)
        world.audit(event)
        self.assertEqual(world.get(state, "grain_produced", "highcourt"), "0")
        self.assertEqual(world.get(state, "grain_curtailed", "highcourt"), "2")
        self.assertEqual(world.get(state, "craft_produced", "highcourt"), "0")
        self.assertEqual(world.get(state, "craft_curtailed", "highcourt"), "2")
        self.assertEqual(world.get(state, "stock", "town_highcourt", "grain"), "60")
