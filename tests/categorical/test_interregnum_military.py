"""Phase-three conservation, admission and cross-system integration."""
from random import Random
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.simulation import simulate
from test_interregnum_commerce import Accounting

MILITARY = {
    "camp", "recruit", "demobilize", "buy_provisions", "requisition",
    "buy_equipment", "receive_stipend", "pay_wages", "order_assault",
    "order_withdraw", "order_garrison", "march_company", "attack_company",
    "besiege", "occupy", "secure_road",
}
A, B = "company_001", "company_002"
HIGH, GREY = "highcourt", "greyhaven"


def set_field(raw, name, args, value):
    """Test fixture alteration, before compiling a new world."""
    field = raw["fields"][name]
    index = 0
    for typ, arg in zip(field["args"], args):
        domain = raw["types"][typ]
        index = index * len(domain) + domain.index(arg)
    field["initial"][index] = value


class MilitaryAccounting(Accounting):
    def population_total(self, state):
        return sum(int(self.get(state, "population", s))
                   for s in self.spec.types["Settlement"]) + sum(
                       int(self.get(state, "strength", a))
                       for a in self.spec.types["Agent"])

    def besieged(self, state, settlement):
        get = self.get
        return any(int(get(state, "strength", a)) > 0 and
                   get(state, "location", a) == get(state, "settlement_region", settlement) and
                   get(state, "allegiance", a) != get(state, "control", settlement) and
                   get(state, "military_order", a) == "assault"
                   for a in self.spec.types["Formation"])

    def audit_day(self, event):
        before, after = event.before, event.after
        get = self.get
        a, action = event.command.actor, event.command.name
        stocks = self.stock(before)
        coins = self.money(before)
        expected = self.total(before)
        population = self.population_total(before)
        strength = {x: int(get(before, "strength", x)) for x in self.spec.types["Agent"]}
        civilians = {s: int(get(before, "population", s)) for s in self.spec.types["Settlement"]}
        if action == "settle_day":
            s = get(before, "agent_settlement", a)
            args = dict(event.command.arguments)
            p, h = civilians[s], int(get(before, "hunger", s))
            season = get(before, "season", get(before, "day"))
            fertility = get(before, "fertility", s)
            full = (p + 1) // 2
            want = full if args["ration"] == "normal" else (full + 1) // 2
            workshop = args["allocation"] == "workshop"
            possible = 0 if not p or fertility == "failed" else max(0, full + 1 +
                {"poor": -1, "normal": 0, "rich": 1}[fertility] +
                {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season] -
                (2 if workshop else 0))
            craft = (p + 2) // 3 if workshop else 0
            if self.besieged(before, s):
                possible, craft = max(0, possible - 2), max(0, craft - 1)
            produced = min(possible, 63 - stocks[a, "grain"])
            stocks[a, "grain"] += produced
            eaten = min(want, stocks[a, "grain"])
            stocks[a, "grain"] -= eaten
            g = get(before, "specialty", s)
            crafted = min(craft, 63 - stocks[a, g])
            stocks[a, g] += crafted
            assert int(get(after, "grain_produced", s)) == produced
            assert int(get(after, "grain_consumed", s)) == eaten
            assert int(get(after, "grain_curtailed", s)) == possible - produced
            assert int(get(after, "craft_produced", s)) == crafted
            assert int(get(after, "craft_curtailed", s)) == craft - crafted
            expected["grain"] += produced - eaten
            expected[g] += crafted
            fed = eaten == full
            assert int(get(after, "hunger", s)) == (max(0, h - 1) if fed else min(3, h + 1))
            if not fed and h == 3 and p:
                civilians[s] -= 1
                population -= 1
        elif action in MILITARY:
            assert get(before, "role", a) == "formation"
            args = dict(event.command.arguments)
            s = get(before, "settlement_at", get(before, "location", a))
            town = get(before, "settlement_agent", s)
            if action in ("buy_provisions", "requisition"):
                stocks[town, "grain"] -= 6
                stocks[a, "grain"] += 6
                if action == "buy_provisions":
                    coins[a] -= 3
                    coins[town] += 3
            if action == "buy_equipment":
                stocks[town, "iron"] -= 2
                stocks[a, "iron"] += 2
                coins[a] -= 2
                coins[town] += 2
            if action == "receive_stipend":
                coins[town] -= 4
                coins[a] += 4
            if action == "pay_wages":
                household = get(before, "settlement_agent", get(before, "home_settlement", a))
                coins[a] -= 1
                coins[household] += 1
            if action == "recruit":
                strength[a] += 1
                civilians[s] -= 1
            if action == "demobilize":
                strength[a] -= 1
                civilians[s] += 1
            if action == "attack_company":
                b = get(before, "formation_agent", args["f"])
                expenditure = 1 + min(1, stocks[b, "iron"])
                stocks[a, "iron"] -= 1
                stocks[b, "iron"] -= expenditure - 1
                expected["iron"] -= expenditure
                loser = b if event.outcome.startswith("won_") else a
                strength[loser] -= 1
                population -= 1
            if action == "besiege":
                stocks[a, "iron"] -= 1
                expected["iron"] -= 1
                assert int(get(after, "fortification", s)) == int(get(before, "fortification", s)) - 1
            if action == "occupy":
                assert get(after, "control", s) == get(before, "allegiance", a)
                assert get(after, "allegiance", town) == get(before, "allegiance", town)
            if action == "march_company":
                goal = get(before, "military_goal", a)
                old = get(before, "location", a)
                road = get(before, "road_at", old, args["d"])
                assert get(before, "road_open", road)
                assert get(after, "location", a) == get(before, "target", road)
            need = (int(get(before, "strength", a)) + 1) // 2
            eaten = min(need, stocks[a, "grain"])
            deserted = int(need > eaten and get(before, "cohesion", a) == "0")
            assert int(get(after, "military_consumed", a)) == eaten
            assert int(get(after, "deserted", a)) == deserted
            stocks[a, "grain"] -= eaten
            expected["grain"] -= eaten
            strength[a] -= deserted
            population -= deserted
        else:
            self.audit_commerce(event)
            assert self.population_total(after) == population
            assert all(int(get(after, "strength", x)) == n for x, n in strength.items())
            return
        assert self.stock(after) == stocks, action
        assert self.money(after) == coins, action
        assert self.total(after) == expected, action
        assert self.population_total(after) == population, action
        assert all(int(get(after, "strength", x)) == n for x, n in strength.items()), action
        assert all(int(get(after, "population", s)) == n for s, n in civilians.items()), action
        assert all(0 <= n <= 63 for n in stocks.values())
        assert all(0 <= n <= 127 for n in coins.values())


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
