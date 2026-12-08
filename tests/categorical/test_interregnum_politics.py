"""Political institutions: conserved transfers and cross-system consequences."""
from collections import Counter
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.simulation import simulate
from test_interregnum_military import A, B, HIGH, GREY, MilitaryAccounting, set_field

from examples.categorical.interregnum.experiments.accounting import CROWN, NORTH, EAST, TOWN, TOWN_ACTIONS, COUNCIL_ACTIONS, PoliticalAccounting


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
