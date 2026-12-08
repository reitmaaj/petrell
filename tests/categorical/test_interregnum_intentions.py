"""Phase five: private knowledge, uncertain actions and persistent coordination."""
from random import Random
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game, compile_specification
from petrell.categorical.query import ReferenceEvaluator
from petrell.categorical.simulation import simulate
from test_interregnum_military import A, B, HIGH, GREY, set_field
from test_interregnum_politics import CROWN, NORTH, PoliticalAccounting


class IntentionalTests(unittest.TestCase):
    def raw(self, *, actor=None, day=None, days=28):
        raw = specification(configuration("miniature", days=days), modular=False, phase=5)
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
        state, event = game.execute(state, choices[0], rng=Random(7))
        audit.audit_politics(event)
        return state, event

    def advance_to(self, game, audit, state, target):
        for _ in range(250):
            actor = game.current_controller(state)
            if actor == target:
                return state
            self.assertFalse(game.finished(state))
            role = audit.get(state, "role", actor)
            if role == "settlement":
                action, args = "settle_day", {"allocation": "farm", "ration": "normal"}
            elif role == "formation":
                action, args = "camp", {}
            elif role == "calendar":
                action, args = "advance_day", {}
            else:
                action, args = "rest", {}
            state, _ = self.command(game, audit, state, action, **args)
        self.fail("target not scheduled")

    def menu(self, game, state):
        return game.decisions(state, game.current_controller(state))

    def menu_names(self, game, state):
        return {d.name for d in self.menu(game, state)}

    def compare_hidden_worlds(self, x, y, actor):
        g1, _, s1 = x
        g2, _, s2 = y
        self.assertEqual(g1.observe(s1, actor).facts, g2.observe(s2, actor).facts)
        m1, m2 = self.menu(g1, s1), self.menu(g2, s2)
        self.assertEqual([d.symbolic for d in m1], [d.symbolic for d in m2])
        self.assertEqual(g1.autonomous_choice(s1, m1, rng=Random(17)).symbolic,
                         g2.autonomous_choice(s2, m2, rng=Random(17)).symbolic)

    def test_sizes_and_legacy_phases(self):
        for size in ("miniature", "standard", "large", "stress"):
            with self.subTest(size=size):
                spec = compile_specification(specification(configuration(size), phase=5))
                self.assertEqual(len(spec.rules), 63)
                self.assertLessEqual(spec.size("Agent") * spec.size("Formation"), 100000)
                fields = {f.name: f for f in spec.fields}
                self.assertEqual(fields["fortification"].visibility, "hidden")
                self.assertEqual(fields["market_restricted"].visibility, "hidden")
                self.assertEqual(fields["fort_report"].visibility, "private")
                self.assertEqual(fields["mandate"].visibility, "private")
        for phase in (1, 2, 3, 4):
            spec = compile_specification(specification(configuration("miniature"), phase=phase))
            self.assertNotIn("FortReport", spec.types)
            if phase >= 3:
                self.assertEqual(next(f for f in spec.fields if f.name == "fortification").visibility,
                                 "public")

    def test_hidden_defences_preserve_admission_and_change_outcome(self):
        raw = self.raw(actor=A)
        set_field(raw, "location", (A,), "r01_01")
        set_field(raw, "military_order", (A,), "assault")
        set_field(raw, "military_goal", (A,), GREY)
        set_field(raw, "strength", (B,), "0")
        set_field(raw, "fortification", (GREY,), "2")
        defended = self.start(raw)
        set_field(raw, "fortification", (GREY,), "0")
        open_city = self.start(raw)
        self.compare_hidden_worlds(defended, open_city, A)
        for (game, audit, initial), level, outcome in (
                (defended, "2", "occupation_blocked"), (open_city, "0", "occupied")):
            self.assertIn("occupy", self.menu_names(game, initial))
            self.assertIn("besiege", self.menu_names(game, initial))
            after, event = self.command(game, audit, initial, "occupy")
            self.assertEqual(event.outcome, outcome)
            self.assertEqual(audit.get(after, "fort_report", A), level)
            self.assertEqual(audit.get(after, "fort_report_target", A), GREY)
            self.assertEqual(audit.get(initial, "fort_report", A), "unknown")
            self.assertEqual(audit.get(after, "control", GREY),
                             "crown" if level == "0" else "house_north")
            self.assertIn('fort_report("' + A + '","' + level + '")',
                          game.observe(after, A).facts)
            self.assertFalse(any(f.startswith('fort_report("' + A + '",')
                                 for f in game.observe(after, NORTH).facts))
            if level == "2":
                self.assertEqual(event.visible_to(NORTH), ())
            # The alternative siege attempt reads the same historical source.
            siege, se = self.command(game, audit, initial, "besiege", d="northwest")
            self.assertEqual(se.outcome, "siege_progress" if level == "2"
                             else "defences_already_open")
            self.assertEqual(audit.get(siege, "fort_report", A),
                             "1" if level == "2" else "0")
            self.assertEqual(audit.get(siege, "stock", A, "iron"),
                             "2" if level == "2" else "3")
            self.assertEqual(audit.get(initial, "fortification", GREY), level)

    def test_hidden_market_access_and_failed_transaction(self):
        raw = self.raw(actor="alden")
        set_field(raw, "location", ("alden",), "r01_01")
        set_field(raw, "mission", ("alden",), "delivering")
        set_field(raw, "market_goal", ("alden",), GREY)
        set_field(raw, "cargo", ("alden",), "2")
        set_field(raw, "cargo_cost", ("alden",), "4")
        set_field(raw, "money", ("alden",), "12")
        set_field(raw, "stock", ("town_greyhaven", "grain"), "4")
        open_market = self.start(raw)
        set_field(raw, "market_restricted", (GREY,), True)
        closed_market = self.start(raw)
        self.compare_hidden_worlds(open_market, closed_market, "alden")
        for (game, audit, state), permitted in ((open_market, True), (closed_market, False)):
            self.assertIn("sell_cargo", self.menu_names(game, state))
            after, event = self.command(game, audit, state, "sell_cargo")
            self.assertEqual(event.outcome, "sold" if permitted else "sale_refused")
            self.assertEqual(audit.get(after, "access_report", "alden"),
                             "permitted" if permitted else "refused")
            self.assertEqual(audit.get(after, "cargo", "alden"), "0" if permitted else "2")
            if not permitted:
                self.assertEqual(audit.money(after), audit.money(state))
                self.assertEqual(audit.stock(after), audit.stock(state))
                self.assertEqual(event.visible_to(CROWN), ())
                again = self.advance_to(game, audit, after, "alden")
                self.assertIn("redirect_cargo", self.menu_names(game, again))
            self.assertFalse(any(f.startswith('access_report("alden",')
                                 for f in game.observe(after, CROWN).facts))
        game, audit, initial = closed_market
        after, event = self.command(game, audit, initial, "inspect_market")
        self.assertEqual(audit.get(after, "access_report", "alden"), "refused")
        self.assertEqual(audit.money(after), audit.money(initial))

    def test_reconnaissance_dispatch_and_original_timestamp(self):
        game, audit, initial = self.start(self.raw(actor=CROWN, day=6))
        state, _ = self.command(game, audit, initial, "request_recon", f=A)
        self.assertTrue(audit.get(state, "recon_requested", A))
        self.assertEqual(audit.get(state, "recon_goal", A), GREY)
        state = self.advance_to(game, audit, state, A)
        state, _ = self.command(game, audit, state, "accept_recon")
        self.assertEqual(audit.get(state, "military_order", A), "recon")
        state = self.advance_to(game, audit, state, A)
        state, _ = self.command(game, audit, state, "march_company", d="southeast")
        state = self.advance_to(game, audit, state, A)
        state, scout = self.command(game, audit, state, "scout_defences")
        seen = audit.get(state, "day")
        self.assertEqual(audit.get(state, "fort_report", A), "2")
        self.assertEqual(audit.get(state, "fort_report_day", A), seen)
        self.assertEqual(audit.get(state, "fort_report", CROWN), "unknown")
        self.assertEqual(scout.visible_to(CROWN), ())
        state = self.advance_to(game, audit, state, A)
        before = state
        self.assertNotEqual(audit.get(state, "day"), seen)
        state, _ = self.command(game, audit, state, "send_dispatch")
        self.assertEqual(audit.get(state, "fort_report", CROWN), "2")
        self.assertEqual(audit.get(state, "fort_report_target", CROWN), GREY)
        self.assertEqual(audit.get(state, "fort_report_day", CROWN), seen)
        self.assertFalse(audit.get(state, "recon_requested", A))
        self.assertEqual(audit.get(state, "military_order", A), "withdraw")
        self.assertEqual(audit.get(state, "military_goal", A), HIGH)
        self.assertEqual(audit.get(before, "fort_report", CROWN), "unknown")
        self.assertIn('fort_report("' + CROWN + '","2")',
                      game.observe(state, CROWN).facts)
        reference = ReferenceEvaluator(game.spec, game.category, state.values)
        for key in reference.derived:
            self.assertEqual(reference.derived[key][1].values(),
                             game._evaluator(state).derived[key][1].values())

    def test_stale_reports_and_newer_dispatch_precedence(self):
        raw = self.raw(actor=CROWN, day=14)
        set_field(raw, "fort_report", (CROWN,), "2")
        set_field(raw, "fort_report_target", (CROWN,), GREY)
        set_field(raw, "fort_report_day", (CROWN,), "7")
        game, audit, initial = self.start(raw)
        self.assertNotIn("request_recon", self.menu_names(game, initial))
        set_field(raw, "fort_report_day", (CROWN,), "0")
        game, audit, initial = self.start(raw)
        self.assertIn("request_recon", self.menu_names(game, initial))

        raw = self.raw(actor=A, day=10)
        for actor, date, report in ((A, "8", "2"), (CROWN, "9", "1")):
            set_field(raw, "fort_report", (actor,), report)
            set_field(raw, "fort_report_target", (actor,), GREY)
            set_field(raw, "fort_report_day", (actor,), date)
        set_field(raw, "dispatch_sent", (A,), False)
        game, audit, initial = self.start(raw)
        after, _ = self.command(game, audit, initial, "send_dispatch")
        self.assertEqual(audit.get(after, "fort_report", CROWN), "1")
        self.assertEqual(audit.get(after, "fort_report_day", CROWN), "9")
        self.assertTrue(audit.get(after, "dispatch_sent", A))

    def test_private_mandates_and_settlement_policy(self):
        game, audit, state = self.start(self.raw(actor=CROWN, day=6))
        after, event = self.command(game, audit, state, "adopt_mandate", p="campaign")
        self.assertEqual(audit.get(after, "mandate", CROWN), "campaign")
        self.assertEqual(audit.get(state, "mandate", CROWN), "consolidate")
        self.assertEqual(event.visible_to(NORTH), ())
        self.assertIn('mandate("' + CROWN + '","campaign")',
                      game.observe(after, CROWN).facts)
        self.assertFalse(any(f.startswith('mandate("' + CROWN + '",')
                             for f in game.observe(after, NORTH).facts))

        raw = self.raw(actor="town_highcourt", day=6)
        set_field(raw, "grievance", (HIGH,), "2")
        game, audit, initial = self.start(raw)
        state, event = self.command(game, audit, initial, "restrict_market",
                                    allocation="farm", ration="normal")
        self.assertTrue(audit.get(state, "market_restricted", HIGH))
        self.assertEqual(audit.get(state, "tax_paid", HIGH), "2")
        self.assertEqual(event.visible_to("alden"), ())
        self.assertIn("own_market_restriction(true)", game.observe(state, "town_highcourt").facts)
        self.assertIn("own_market_restriction(false)", game.observe(state, "alden").facts)

    def test_fortification_repair_consumes_timber_in_both_production_cases(self):
        for actor, town, allocation in (("town_highcourt", HIGH, "workshop"),
                                         ("town_greyhaven", GREY, "farm")):
            with self.subTest(town=town):
                raw = self.raw(actor=actor)
                set_field(raw, "fortification", (town,), "0")
                set_field(raw, "stock", (actor, "timber"), "2")
                game, audit, state = self.start(raw)
                after, _ = self.command(game, audit, state, "repair_defences",
                                        allocation=allocation, ration="normal")
                self.assertEqual(audit.get(after, "fortification", town), "1")
                self.assertEqual(audit.get(after, "stock", actor, "timber"),
                                 "2" if allocation == "workshop" else "0")

    def test_autonomous_accounting(self):
        game, audit, _ = self.start(self.raw(days=28))
        state, report = simulate(game, rounds=250, seed=7, on_step=audit.audit_politics)
        self.assertTrue(report["finished"])
        self.assertEqual(report["activations"], 212)
        audit.audit_ballots(state)
