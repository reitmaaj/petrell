"""Phase-three conservation, admission and cross-system integration."""
from random import Random
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.simulation import simulate
from test_interregnum_commerce import Accounting

from examples.categorical.interregnum.experiments.accounting import MILITARY, A, B, HIGH, GREY, MilitaryAccounting, set_field


class MilitaryTests(unittest.TestCase):
    def raw(self, **overrides):
        return specification(configuration("miniature", days=14, **overrides),
                             modular=False, phase=3)

    def start(self, raw):
        game = Game.compile(raw)
        return game, MilitaryAccounting(game.spec), game.initial_state()

    def command(self, game, audit, state, action, rng=None, **args):
        actor = game.current_controller(state)
        matches = [d for d in game.decisions(state, actor) if d.name == action and
                   dict(d.arguments) == {"a": actor, **args}]
        self.assertEqual(len(matches), 1, (actor, action, args))
        state, event = game.execute(state, matches[0], rng=rng)
        audit.audit_day(event)
        return state, event

    def next_company(self, game, audit, state):
        while game.current_controller(state) != A:
            self.assertFalse(game.finished(state))
            actor = game.current_controller(state)
            role = audit.get(state, "role", actor)
            if role == "settlement":
                state, _ = self.command(game, audit, state, "settle_day",
                                        allocation="farm", ration="normal")
            elif role == "formation":
                state, _ = self.command(game, audit, state, "camp")
            elif role == "calendar":
                state, _ = self.command(game, audit, state, "advance_day")
            else:
                state, _ = self.command(game, audit, state, "rest")
        return state

    def fixture(self):
        raw = self.raw()
        set_field(raw, "turn", (), A)
        return raw

    def test_sizes_and_legacy_phases(self):
        for size in ("miniature", "standard", "large", "stress"):
            with self.subTest(size=size):
                spec = compile_specification(specification(configuration(size), phase=3))
                self.assertEqual(len(spec.rules), 30)
                self.assertLessEqual(spec.size("Agent") * spec.size("Formation"), 100000)
        for phase in (1, 2):
            spec = compile_specification(specification(configuration("miniature"), phase=phase))
            self.assertNotIn("Formation", spec.types)
        raw = configuration("miniature")
        raw["formations"] = 0
        compile_specification(specification(raw, phase=3))

    def test_recruit_and_demobilize(self):
        game, audit, state = self.start(self.fixture())
        self.assertNotIn("rest", {d.name for d in game.decisions(state, A)})
        state, _ = self.command(game, audit, state, "recruit")
        self.assertEqual(audit.get(state, "strength", A), "3")
        self.assertEqual(audit.get(state, "population", HIGH), "5")
        state = self.next_company(game, audit, state)
        state, _ = self.command(game, audit, state, "demobilize")
        self.assertEqual(audit.get(state, "strength", A), "2")
        self.assertEqual(audit.get(state, "population", HIGH), "6")

    def test_wages_supply_and_desertion(self):
        raw = self.fixture()
        set_field(raw, "day", (), "6")
        game, audit, state = self.start(raw)
        state, _ = self.command(game, audit, state, "pay_wages")
        self.assertEqual(audit.get(state, "money", A), "7")
        self.assertEqual(audit.get(state, "money", "town_highcourt"), "49")
        raw = self.fixture()
        set_field(raw, "stock", (A, "grain"), "0")
        set_field(raw, "cohesion", (A,), "0")
        game, audit, state = self.start(raw)
        after, _ = self.command(game, audit, state, "buy_provisions")
        self.assertEqual(audit.get(after, "stock", A, "grain"), "5")
        self.assertEqual(audit.get(after, "money", A), "5")
        after, _ = self.command(game, audit, state, "requisition")
        self.assertEqual(audit.get(after, "stock", A, "grain"), "5")
        self.assertEqual(audit.get(after, "money", A), "8")
        after, _ = self.command(game, audit, state, "camp")
        self.assertEqual(audit.get(after, "deserted", A), "1")
        self.assertEqual(audit.get(after, "strength", A), "1")

    def test_merchant_delivery_enables_military_supply(self):
        raw = self.fixture()
        set_field(raw, "turn", (), "alden")
        set_field(raw, "location", ("alden",), "r01_01")
        set_field(raw, "mission", ("alden",), "delivering")
        set_field(raw, "market_goal", ("alden",), GREY)
        set_field(raw, "cargo", ("alden",), "2")
        set_field(raw, "cargo_cost", ("alden",), "4")
        set_field(raw, "money", ("alden",), "12")
        set_field(raw, "stock", ("town_greyhaven", "grain"), "4")
        set_field(raw, "stock", (B, "grain"), "0")
        game, audit, initial = self.start(raw)
        for sell in (False, True):
            with self.subTest(sell=sell):
                state, _ = self.command(game, audit, initial,
                                        "sell_cargo" if sell else "rest")
                state, _ = self.command(game, audit, state, "rest")  # Mara
                state, _ = self.command(game, audit, state, "camp")  # Company A
                self.assertEqual(game.current_controller(state), B)
                names = {d.name for d in game.decisions(state, B)}
                self.assertEqual("buy_provisions" in names, sell)
                self.assertEqual("requisition" in names, sell)
                if sell:
                    state, _ = self.command(game, audit, state, "buy_provisions")
                    self.assertEqual(audit.get(state, "stock", "town_greyhaven", "grain"), "0")
                    self.assertEqual(audit.get(state, "stock", B, "grain"), "4")

    def test_equipment_stipend_and_unpaid_wages(self):
        raw = self.fixture()
        set_field(raw, "stock", ("town_highcourt", "iron"), "2")
        game, audit, state = self.start(raw)
        after, _ = self.command(game, audit, state, "buy_equipment")
        self.assertEqual(audit.get(after, "stock", A, "iron"), "5")
        self.assertEqual(audit.get(after, "money", A), "6")
        after, _ = self.command(game, audit, state, "receive_stipend")
        self.assertEqual(audit.get(after, "money", A), "12")
        raw = self.fixture()
        set_field(raw, "day", (), "6")
        set_field(raw, "money", (A,), "0")
        game, audit, state = self.start(raw)
        self.assertNotIn("pay_wages", {d.name for d in game.decisions(state, A)})
        after, _ = self.command(game, audit, state, "camp")
        self.assertEqual(audit.get(after, "cohesion", A), "2")

    def test_weighted_battle_and_equipment(self):
        raw = self.fixture()
        set_field(raw, "location", (A,), "r01_01")
        game, audit, state = self.start(raw)
        self.assertNotIn("occupy", {d.name for d in game.decisions(state, A)})
        outcomes = set()
        for seed in range(16):
            after, event = self.command(game, audit, state, "attack_company", Random(seed), f=B)
            outcomes.add(event.outcome)
            self.assertEqual(audit.get(after, "stock", A, "iron"), "2")
            self.assertEqual(audit.get(after, "stock", B, "iron"), "2")
        self.assertEqual(outcomes, {"won_disadvantage", "lost_disadvantage"})

    def test_siege_blockade_occupation_and_reopening(self):
        raw = self.fixture()
        set_field(raw, "location", (A,), "r01_01")
        set_field(raw, "strength", (B,), "0")
        set_field(raw, "military_order", (A,), "assault")
        set_field(raw, "military_goal", (A,), GREY)
        game, audit, state = self.start(raw)
        self.assertTrue(audit.besieged(state, GREY))
        before = state
        idx = game.spec.encode("Settlement", HIGH) * game.spec.size("Region")
        idx += game.spec.encode("Region", "r01_01")
        self.assertEqual(game._evaluator(before).tables["route_distance"][1](idx), 1)
        state, _ = self.command(game, audit, state, "besiege", d="northwest")
        self.assertEqual(audit.get(state, "fortification", GREY), "1")
        self.assertFalse(audit.get(state, "road_open", "r01_01_northwest"))
        self.assertEqual(game._evaluator(state).tables["route_distance"][1](idx), 2)
        self.assertEqual(game._evaluator(before).tables["route_distance"][1](idx), 1)
        state = self.next_company(game, audit, state)
        self.assertEqual(audit.get(state, "grain_produced", GREY), "2")
        state, _ = self.command(game, audit, state, "besiege", d="east")
        state = self.next_company(game, audit, state)
        state, _ = self.command(game, audit, state, "occupy")
        self.assertEqual(audit.get(state, "control", GREY), "crown")
        self.assertEqual(audit.get(state, "allegiance", "town_greyhaven"), "house_north")
        self.assertFalse(audit.besieged(state, GREY))
        state = self.next_company(game, audit, state)
        self.assertEqual(audit.get(state, "grain_produced", GREY), "4")
        state, _ = self.command(game, audit, state, "secure_road", d="northwest")
        self.assertEqual(game._evaluator(state).tables["route_distance"][1](idx), 1)
        ref = ReferenceEvaluator(game.spec, game.category, state.values)
        self.assertEqual(ref.tables["route_distance"][1].values(),
                         game._evaluator(state).tables["route_distance"][1].values())

    def test_autonomous_military_and_accounting(self):
        game, audit, _ = self.start(self.raw())
        state, report = simulate(game, rounds=120, seed=7, on_step=audit.audit_day)
        self.assertTrue(report["finished"])
        self.assertEqual(report["activations"], 100)
        self.assertGreater(report["commands"].get("recruit", 0), 0)
        self.assertGreater(report["commands"].get("order_assault", 0), 0)
        self.assertGreater(report["commands"].get("march_company", 0), 0)
        self.assertEqual(sum(report["commands"].get(k, 0) for k in MILITARY), 28)
