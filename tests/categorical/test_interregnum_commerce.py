"""Commerce: actual transfers, exact routes, and independent accounting."""
from collections import Counter
import json
from itertools import product
from random import Random
import unittest

from examples.categorical.interregnum.generate import ROOT, configuration, specification, world_module
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.replay import replay
from petrell.categorical.simulation import simulate
from test_interregnum import World


from examples.categorical.interregnum.experiments.accounting import Accounting


class CommerceTests(unittest.TestCase):
    def game(self, **overrides):
        return Game.compile(specification(configuration("miniature", **overrides), phase=2))

    def test_world_module_selects_requested_phase(self):
        c = configuration("miniature")
        first = world_module(c, phase=1)["declarations"]
        second = world_module(c, phase=2)["declarations"]
        self.assertNotIn("paths", first)
        self.assertNotIn("Money", first["types"])
        self.assertIn("route_distance", second["paths"])
        self.assertIn("Money", second["types"])
        self.assertIn("cargo", second["fields"])
        self.assertEqual(first["types"]["Phase"], second["types"]["Phase"])
        for name, field in first["fields"].items():
            self.assertEqual(field, second["fields"][name])

    def test_all_sizes_with_default_budget(self):
        for size in ("miniature", "standard", "large", "stress"):
            with self.subTest(size=size):
                spec = compile_specification(specification(configuration(size), phase=2))
                self.assertEqual(len(spec.paths), 1)
                self.assertLessEqual(spec.size("Region") * spec.size("Settlement"), 100000)

    def test_checked_trade(self):
        game = self.game(failed_harvests=["greyhaven"])
        audit = Accounting(game.spec)
        script = json.loads((ROOT / "runthroughs" / "first_trade.json").read_text())
        result = replay(game, script, viewer="alden",
                        on_step=lambda step: audit.audit_commerce(step.event))
        self.assertEqual(audit.get(result.state, "money", "alden"), "19")
        self.assertEqual(audit.get(result.state, "stock", "town_greyhaven", "grain"), "2")
        self.assertEqual(audit.get(result.state, "cargo", "alden"), "0")

    def test_autonomous_trade_and_detour(self):
        for closed in ([], ["r01_00_southeast"]):
            game = self.game(days=14, failed_harvests=["greyhaven"], closed_roads=closed)
            audit = Accounting(game.spec)
            ranks = game._evaluator(game.initial_state()).tables["route_distance"][1]
            z = game.spec.encode("Region", "r01_00")
            s = game.spec.encode("Settlement", "greyhaven")
            self.assertEqual(ranks(s * game.spec.size("Region") + z), 2 if closed else 1)
            events = []

            def check(event):
                audit.audit_commerce(event)
                if event.command.name in ("purchase_cargo", "follow_route", "sell_cargo"):
                    events.append(event)

            state, report = simulate(game, rounds=120, seed=7, on_step=check)
            self.assertTrue(report["finished"])
            self.assertGreater(report["commands"].get("purchase_cargo", 0), 0)
            self.assertGreater(report["commands"].get("sell_cargo", 0), 0)
            first_sale = next(i for i, e in enumerate(events) if e.command.name == "sell_cargo")
            first_steps = [e for e in events[:first_sale] if e.command.name == "follow_route"]
            self.assertEqual(len(first_steps), 2 if closed else 1)
            reference = ReferenceEvaluator(game.spec, game.category, state.values)
            self.assertEqual(reference.tables["route_distance"][1].values(),
                             game._evaluator(state).tables["route_distance"][1].values())
            # The initial rank table was evaluated before simulate() installed
            # its counters. With no road changes, every successor reuses it.
            metrics = report["inference"]
            self.assertEqual(metrics.get("path_updates", 0), 0)
            self.assertGreater(metrics.get("path_tables_reused", 0), 0)
            self.assertEqual(metrics["path_tables_reused"], metrics["evaluators"])
            self.assertIs(game._evaluator(state).tables["route_distance"][1], ranks)

    def test_live_closure_reopening_and_history_branch(self):
        game = self.game(days=14)
        audit = Accounting(game.spec)
        rng = Random(7)
        state = game.initial_state()
        while game.current_controller(state) != "institution_001":
            actor = game.current_controller(state)
            state, event = game.execute(state, game.autonomous_choice(
                state, game.decisions(state, actor), rng=rng), rng=rng)
            audit.audit_commerce(event)
        before = state
        old = game._evaluator(before).tables["route_distance"][1]
        menu = game.decisions(before, "institution_001")
        close = next(d for d in menu if d.name == "close_road" and
                     dict(d.arguments)["d"] == "southeast")
        state, event = game.execute(before, close, rng=rng)
        audit.audit_commerce(event)
        new = game._evaluator(state).tables["route_distance"][1]
        idx = game.spec.encode("Settlement", "greyhaven") * game.spec.size("Region")
        idx += game.spec.encode("Region", "r01_00")
        self.assertEqual((old(idx), new(idx)), (1, 2))
        self.assertEqual(game._evaluator(before).tables["route_distance"][1](idx), 1)
        self.assertEqual(game._evaluator(state).tables["route_distance"][1](idx), 2)
        while not game.finished(state) and game.current_controller(state) != "institution_001":
            actor = game.current_controller(state)
            state, event = game.execute(state, game.autonomous_choice(
                state, game.decisions(state, actor), rng=rng), rng=rng)
            audit.audit_commerce(event)
        opening = next(d for d in game.decisions(state, "institution_001")
                       if d.name == "open_road" and dict(d.arguments)["d"] == "southeast")
        state, event = game.execute(state, opening, rng=rng)
        audit.audit_commerce(event)
        self.assertEqual(game._evaluator(state).tables["route_distance"][1](idx), 1)
