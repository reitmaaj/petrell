"""Political institutions: conserved transfers and cross-system consequences."""
from collections import Counter
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.simulation import simulate
from test_interregnum_military import A, B, HIGH, GREY, MilitaryAccounting, set_field

CROWN, NORTH, EAST = "council_crown", "council_house_north", "council_house_east"
TOWN = {"highcourt": "town_highcourt", "greyhaven": "town_greyhaven"}
TOWN_ACTIONS = {"settle_day", "recognize_controller", "reclaim_self_rule",
                "restrict_market", "reopen_market", "repair_defences"}
COUNCIL_ACTIONS = {
    "offer_peace", "accept_peace", "break_peace", "retract_peace", "endorse_claim",
    "seat_sovereign", "vacate_crown", "grant_relief", "subsidize_company",
    "offer_commission", "cancel_commission", "set_council_goal",
    "remit_royal_due", "royal_subsidy", "adopt_mandate", "request_recon", "cancel_recon",
}


class PoliticalAccounting(MilitaryAccounting):
    def besieged(self, state, settlement):
        get = self.get
        return any(int(get(state, "strength", a)) > 0 and
                   get(state, "location", a) == get(state, "settlement_region", settlement) and
                   not get(state, "pact", get(state, "allegiance", a),
                           get(state, "control", settlement)) and
                   get(state, "military_order", a) == "assault"
                   for a in self.spec.types["Formation"])

    def audit_politics(self, event):
        before, after = event.before, event.after
        get = self.get
        a, action = event.command.actor, event.command.name
        args = dict(event.command.arguments)
        stocks, coins = self.stock(before), self.money(before)
        expected = self.total(before)
        people = self.population_total(before)
        strength = {x: int(get(before, "strength", x)) for x in self.spec.types["Agent"]}
        civilians = {s: int(get(before, "population", s)) for s in self.spec.types["Settlement"]}
        side = get(before, "allegiance", a)

        def transfer(source, target, amount):
            assert source != target
            assert coins[source] >= amount and coins[target] + amount <= 127
            coins[source] -= amount
            coins[target] += amount

        if action in TOWN_ACTIONS:
            s = get(before, "agent_settlement", a)
            p, h = civilians[s], int(get(before, "hunger", s))
            full = (p + 1) // 2
            want = full if args["ration"] == "normal" else (full + 1) // 2
            fertility = get(before, "fertility", s)
            season = get(before, "season", get(before, "day"))
            workshop = args["allocation"] == "workshop"
            possible = 0 if not p or fertility == "failed" else max(0, full + 1 +
                {"poor": -1, "normal": 0, "rich": 1}[fertility] +
                {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season] -
                (2 if workshop else 0))
            craft = (p + 2) // 3 if workshop else 0
            siege = self.besieged(before, s)
            if siege:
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
            new_hunger = max(0, h - 1) if fed else min(3, h + 1)
            assert int(get(after, "hunger", s)) == new_hunger
            if not fed and h == 3 and p:
                civilians[s] -= 1
                people -= 1
            controller = get(before, "control", s)
            recipient = get(before, "council_of", controller)
            grievance = int(get(before, "grievance", s))
            weekly = int(get(before, "day")) % 7 == 6
            taxed = (action in {"settle_day", "restrict_market", "reopen_market",
                                "repair_defences"} and weekly and
                     get(before, "recognition", s) == controller and grievance != 3 and
                     not siege and coins[a] >= 10 and coins[recipient] <= 125 and p > 0)
            amount = 2 if taxed else 0
            assert int(get(after, "tax_paid", s)) == amount
            if amount:
                transfer(a, recipient, amount)
            expected_grievance = min(3, grievance + 1) if siege or new_hunger else (
                max(0, grievance - 1) if weekly else grievance)
            assert int(get(after, "grievance", s)) == expected_grievance
            if action == "repair_defences":
                stocks[a, "timber"] -= 2
                expected["timber"] -= 2
                assert int(get(after, "fortification", s)) == int(get(before, "fortification", s)) + 1
        elif action in COUNCIL_ACTIONS:
            assert get(before, "is_council", a)
            if action == "grant_relief":
                transfer(a, get(before, "settlement_agent", args["s"]), 4)
            if action == "subsidize_company":
                transfer(a, get(before, "formation_agent", args["f"]), 4)
            if action == "remit_royal_due":
                transfer(a, get(before, "council_of", get(before, "sovereign")), 2)
            if action == "royal_subsidy":
                transfer(a, get(before, "council_of", args["g"]), 4)
        elif action in {"accept_commission", "fulfil_commission", "default_commission",
                        "release_commission", "stand_down", "reconstitute_company",
                        "scout_defences", "accept_recon", "send_dispatch", "abandon_recon"} or (
                action == "besiege" and event.outcome == "defences_already_open") or (
                action == "occupy" and event.outcome == "occupation_blocked"):
            if action == "accept_commission":
                transfer(get(before, "council_of", side), a, 6)
            if action == "reconstitute_company":
                s = get(before, "home_settlement", a)
                stocks[get(before, "settlement_agent", s), "grain"] -= 4
                stocks[a, "grain"] += 4
                civilians[s] -= 1
                strength[a] += 1
            need = (int(get(before, "strength", a)) + 1) // 2
            eaten = min(need, stocks[a, "grain"])
            deserted = int(eaten < need and get(before, "cohesion", a) == "0")
            assert int(get(after, "military_consumed", a)) == eaten
            assert int(get(after, "deserted", a)) == deserted
            stocks[a, "grain"] -= eaten
            expected["grain"] -= eaten
            strength[a] -= deserted
            people -= deserted
        elif action == "inspect_market" or event.outcome in {"purchase_refused", "sale_refused"}:
            assert all(get(before, field, x) == get(after, field, x)
                       for field in ("cargo", "cargo_cost", "mission", "market_goal")
                       for x in self.spec.types["Agent"])
        else:
            # The inherited oracle independently checks all earlier commands,
            # including exact account balances, civilian and troop transfers.
            self.audit_day(event)
            self.audit_ballots(after)
            return
        assert self.stock(after) == stocks, action
        assert self.money(after) == coins, action
        assert self.total(after) == expected, action
        assert self.population_total(after) == people, action
        assert all(int(get(after, "strength", x)) == n for x, n in strength.items())
        assert all(int(get(after, "population", s)) == n for s, n in civilians.items())
        self.audit_ballots(after)

    def audit_ballots(self, state):
        get = self.get
        factions = self.spec.types["Faction"]
        actual = Counter(get(state, "endorsement", f) for f in factions)
        assert all(int(get(state, "votes", f)) == actual[f] for f in factions)
        assert all(get(state, "pact", f, g) == get(state, "pact", g, f)
                   for f in factions for g in factions)
        assert all(get(state, "pact", f, f) for f in factions)


class PoliticsTests(unittest.TestCase):
    def raw(self, *, days=28, actor=None, day=None):
        raw = specification(configuration("miniature", days=days), modular=False, phase=4)
        if actor is not None:
            set_field(raw, "turn", (), actor)
        if day is not None:
            set_field(raw, "day", (), str(day))
        return raw

    def start(self, raw):
        game = Game.compile(raw)
        audit = PoliticalAccounting(game.spec)
        state = game.initial_state()
        audit.audit_ballots(state)
        return game, audit, state

    def command(self, game, audit, state, action, **args):
        actor = game.current_controller(state)
        choices = [d for d in game.decisions(state, actor) if d.name == action and
                   dict(d.arguments) == {"a": actor, **args}]
        self.assertEqual(len(choices), 1, (actor, action, args))
        state, event = game.execute(state, choices[0])
        audit.audit_politics(event)
        return state

    def advance_to(self, game, audit, state, target):
        for _ in range(200):
            actor = game.current_controller(state)
            if actor == target:
                return state
            self.assertFalse(game.finished(state))
            role = audit.get(state, "role", actor)
            if role == "settlement":
                state = self.command(game, audit, state, "settle_day",
                                     allocation="farm", ration="normal")
            elif role == "formation":
                state = self.command(game, audit, state, "camp")
            elif role == "calendar":
                state = self.command(game, audit, state, "advance_day")
            else:
                state = self.command(game, audit, state, "rest")
        self.fail("target not scheduled")

    def menu(self, game, state):
        return {d.name for d in game.decisions(state, game.current_controller(state))}

    def test_sizes_and_previous_phases(self):
        for size, agents in (("miniature", 11), ("standard", 68),
                             ("large", 200), ("stress", 588)):
            with self.subTest(size=size):
                spec = compile_specification(specification(configuration(size), phase=4))
                self.assertEqual(spec.size("Agent"), agents)
                self.assertEqual(len(spec.rules), 52)
                self.assertLessEqual(spec.size("Agent") * spec.size("Formation"), 100000)
        for phase in (1, 2, 3):
            spec = compile_specification(specification(configuration("miniature"), phase=phase))
            self.assertEqual(spec.size("Agent"), 8)
            self.assertNotIn("Commission", spec.types)

    def test_tax_recognition_and_resistance(self):
        raw = self.raw(actor="town_highcourt", day=6)
        game, audit, state = self.start(raw)
        after = self.command(game, audit, state, "settle_day", allocation="farm", ration="normal")
        self.assertEqual(audit.get(after, "tax_paid", HIGH), "2")
        self.assertEqual(audit.get(after, "money", CROWN), "10")
        self.assertEqual(audit.get(after, "money", "town_highcourt"), "46")

        set_field(raw, "control", (HIGH,), "house_north")
        game, audit, state = self.start(raw)
        after = self.command(game, audit, state, "settle_day", allocation="farm", ration="normal")
        self.assertEqual(audit.get(after, "tax_paid", HIGH), "0")
        after = self.command(game, audit, state, "recognize_controller",
                             allocation="farm", ration="normal")
        self.assertEqual(audit.get(after, "recognition", HIGH), "house_north")
        self.assertEqual(audit.get(after, "allegiance", "town_highcourt"), "crown")

        set_field(raw, "recognition", (HIGH,), "house_north")
        set_field(raw, "grievance", (HIGH,), "3")
        set_field(raw, "location", (B,), "r01_00")
        game, audit, state = self.start(raw)
        self.assertNotIn("reclaim_self_rule", self.menu(game, state))
        set_field(raw, "location", (B,), "r01_01")
        game, audit, state = self.start(raw)
        after = self.command(game, audit, state, "reclaim_self_rule",
                             allocation="farm", ration="normal")
        self.assertEqual(audit.get(after, "control", HIGH), "crown")
        self.assertEqual(audit.get(after, "recognition", HIGH), "crown")

    def test_treaty_changes_military_admission_and_siege(self):
        raw = self.raw(actor=CROWN, day=6)
        set_field(raw, "location", (A,), "r01_01")
        set_field(raw, "military_order", (A,), "assault")
        set_field(raw, "military_goal", (A,), GREY)
        set_field(raw, "commission", (A,), "active")
        set_field(raw, "commission_goal", (A,), GREY)
        game, audit, initial = self.start(raw)
        war = self.advance_to(game, audit, initial, A)
        self.assertIn("attack_company", self.menu(game, war))
        self.assertTrue(audit.besieged(war, GREY))
        peace = self.command(game, audit, initial, "offer_peace", g="house_north")
        peace = self.command(game, audit, peace, "accept_peace", g="crown")
        peace = self.advance_to(game, audit, peace, A)
        self.assertNotIn("attack_company", self.menu(game, peace))
        self.assertFalse(audit.besieged(peace, GREY))
        self.assertIn("release_commission", self.menu(game, peace))
        after = self.command(game, audit, peace, "release_commission")
        self.assertEqual(audit.get(after, "commission", A), "none")
        self.assertEqual(audit.get(after, "military_order", A), "garrison")
        self.assertIn("attack_company", self.menu(game, war))
        reference = ReferenceEvaluator(game.spec, game.category, after.values)
        for key in reference.derived:
            self.assertEqual(reference.derived[key][1].values(),
                             game._evaluator(after).derived[key][1].values())

    def test_commission_payment_fulfilment_and_default(self):
        raw = self.raw(actor=CROWN, day=6)
        game, audit, state = self.start(raw)
        state = self.command(game, audit, state, "offer_commission", f=A)
        self.assertEqual(audit.get(state, "money", CROWN), "8")
        state = self.advance_to(game, audit, state, A)
        before_coins = int(audit.get(state, "money", A))
        state = self.command(game, audit, state, "accept_commission")
        self.assertEqual(audit.get(state, "commission", A), "active")
        self.assertEqual(int(audit.get(state, "money", A)), before_coins + 6)
        self.assertEqual(audit.get(state, "military_goal", A), GREY)

        raw = self.raw(actor=A)
        set_field(raw, "commission", (A,), "active")
        set_field(raw, "commission_goal", (A,), GREY)
        set_field(raw, "location", (A,), "r01_01")
        set_field(raw, "control", (GREY,), "crown")
        game, audit, state = self.start(raw)
        after = self.command(game, audit, state, "fulfil_commission")
        self.assertEqual(audit.get(after, "service_standing", A), "2")
        self.assertEqual(audit.get(after, "commission", A), "none")
        after = self.command(game, audit, state, "default_commission")
        self.assertEqual(audit.get(after, "service_standing", A), "0")

    def test_election_royal_dues_and_loss_of_majority(self):
        raw = self.raw(actor=NORTH, day=6)
        game, audit, initial = self.start(raw)
        self.assertNotIn("seat_sovereign", self.menu(game, initial))
        state = self.command(game, audit, initial, "endorse_claim", g="crown")
        self.assertEqual(audit.get(state, "votes", "crown"), "2")
        self.assertEqual(audit.get(state, "votes", "house_north"), "0")
        state = self.advance_to(game, audit, state, CROWN)
        state = self.command(game, audit, state, "seat_sovereign")
        self.assertFalse(audit.get(state, "crown_vacant"))
        self.assertEqual(audit.get(state, "sovereign"), "crown")
        state = self.command(game, audit, state, "endorse_claim", g="house_north")
        state = self.command(game, audit, state, "vacate_crown")
        self.assertTrue(audit.get(state, "crown_vacant"))

        raw = self.raw(actor=NORTH, day=6)
        set_field(raw, "crown_vacant", (), False)
        set_field(raw, "endorsement", ("house_north",), "crown")
        set_field(raw, "votes", ("crown",), "2")
        set_field(raw, "votes", ("house_north",), "0")
        set_field(raw, "money", (NORTH,), "20")
        game, audit, state = self.start(raw)
        state = self.command(game, audit, state, "remit_royal_due")
        self.assertEqual(audit.get(state, "money", CROWN), "10")
        self.assertEqual(audit.get(state, "money", NORTH), "18")

    def test_unfunded_commission_and_relief(self):
        raw = self.raw(actor=A)
        set_field(raw, "commission", (A,), "offered")
        set_field(raw, "commission_goal", (A,), GREY)
        set_field(raw, "money", (CROWN,), "5")
        game, audit, state = self.start(raw)
        self.assertNotIn("accept_commission", self.menu(game, state))
        raw = self.raw(actor=CROWN, day=6)
        set_field(raw, "commission", (A,), "offered")
        set_field(raw, "commission_goal", (A,), GREY)
        set_field(raw, "money", (CROWN,), "5")
        game, audit, state = self.start(raw)
        after = self.command(game, audit, state, "cancel_commission", f=A)
        self.assertEqual(audit.get(after, "commission", A), "none")
        self.assertEqual(audit.get(after, "money", CROWN), "5")

        raw = self.raw(actor=CROWN, day=6)
        set_field(raw, "control", (GREY,), "crown")
        set_field(raw, "grievance", (GREY,), "2")
        game, audit, state = self.start(raw)
        after = self.command(game, audit, state, "grant_relief", s=GREY)
        self.assertEqual(audit.get(after, "grievance", GREY), "1")
        self.assertEqual(audit.get(after, "recognition", GREY), "house_north")
        self.assertEqual(audit.get(after, "money", CROWN), "4")
        self.assertEqual(audit.get(after, "money", "town_greyhaven"), "52")

    def test_reconstitution_and_autonomous_accounting(self):
        raw = self.raw(actor=A)
        set_field(raw, "strength", (A,), "0")
        set_field(raw, "stock", (A, "grain"), "0")
        game, audit, state = self.start(raw)
        state = self.command(game, audit, state, "reconstitute_company")
        self.assertEqual(audit.get(state, "strength", A), "1")
        self.assertEqual(audit.get(state, "population", HIGH), "5")
        self.assertEqual(audit.get(state, "stock", A, "grain"), "4")

        game, audit, _ = self.start(self.raw())
        taxes = []

        def check(event):
            audit.audit_politics(event)
            if event.command.name in TOWN_ACTIONS:
                s = audit.get(event.before, "agent_settlement", event.command.actor)
                taxes.append(int(audit.get(event.after, "tax_paid", s)))

        state, report = simulate(game, rounds=250, seed=7, on_step=check)
        self.assertTrue(report["finished"])
        self.assertEqual(report["activations"], 212)
        self.assertGreater(sum(taxes), 0)
        self.assertGreater(sum(report["commands"].get(k, 0) for k in COUNCIL_ACTIONS), 0)
        audit.audit_ballots(state)
