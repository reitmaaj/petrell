"""Phase six keeps demography and provisioning explicit."""
from random import Random
from tempfile import TemporaryDirectory
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from examples.categorical.interregnum.experiments.accounting import (
    A, B, HIGH, GREY, PoliticalAccounting, set_field)
from examples.categorical.interregnum.experiments.runner import run_case, build_world
from examples.categorical.interregnum.experiments.report import summarize
from petrell.categorical import Game, compile_specification
from petrell.categorical.simulation import simulate


class SustainabilityTests(unittest.TestCase):
    def raw(self, actor=A, *, days=28, failed=False):
        raw = specification(configuration("miniature", days=days,
                            failed_harvests=[GREY] if failed else []),
                            modular=False, phase=6)
        set_field(raw, "turn", (), actor)
        return raw

    def start(self, raw):
        game = Game.compile(raw)
        audit = PoliticalAccounting(game.spec)
        state = game.initial_state()
        return game, audit, state

    def menu(self, game, state):
        return {d.name for d in game.decisions(state, game.current_controller(state))}

    def command(self, game, audit, state, action, **args):
        actor = game.current_controller(state)
        choices = [d for d in game.decisions(state, actor)
                   if d.name == action and dict(d.arguments) == {"a": actor, **args}]
        self.assertEqual(len(choices), 1, (action, args))
        state, event = game.execute(state, choices[0], rng=Random(7))
        audit.audit_politics(event)
        return state, event

    def test_sizes_and_control(self):
        for size in ("miniature", "standard", "large", "stress"):
            spec = compile_specification(specification(configuration(size), phase=6))
            self.assertEqual(len(spec.rules), 64)
            self.assertEqual(spec.size("Population"), 13)
            self.assertLessEqual(spec.size("Agent") * spec.size("Formation"), 100000)
            self.assertEqual(spec.size("Displaced"),
                             12 * spec.size("Settlement") + 8 * spec.size("Formation") + 1)
        old = specification(configuration("miniature", days=7), phase=5, modular=False)
        self.assertNotIn("displaced", old["fields"])

    def test_desertion_preserves_living_population_and_location(self):
        raw = self.raw()
        # A deserts in the countryside of Greyhaven, not its home town.
        set_field(raw, "location", (A,), "r02_01")
        set_field(raw, "stock", (A, "grain"), "0")
        set_field(raw, "cohesion", (A,), "0")
        game, audit, before = self.start(raw)
        catchment = audit.get(before, "catchment", "r02_01")
        self.assertEqual(catchment, GREY)
        after, event = self.command(game, audit, before, "camp")
        self.assertEqual(audit.get(after, "deserted", A), "1")
        self.assertEqual(audit.get(after, "strength", A), "1")
        self.assertEqual(audit.get(after, "displaced", GREY), "1")
        self.assertEqual(audit.get(after, "displaced", HIGH), "0")
        self.assertEqual(audit.population_total(after), audit.population_total(before))
        self.assertEqual(audit.get(before, "displaced", GREY), "0")
        # Voluntary release is a distinct transfer, never a double loss.
        after, _ = self.command(game, audit, before, "release_to_catchment")
        self.assertEqual(audit.get(after, "deserted", A), "0")
        self.assertEqual(audit.get(after, "displaced", GREY), "1")
        self.assertEqual(audit.population_total(after), audit.population_total(before))

    def test_displaced_feeding_resettlement_and_starvation(self):
        raw = self.raw("town_highcourt")
        set_field(raw, "displaced", (HIGH,), "2")
        game, audit, before = self.start(raw)
        after, _ = self.command(game, audit, before, "settle_day",
                                allocation="farm", ration="normal")
        self.assertEqual(audit.get(after, "displaced_consumed", HIGH), "1")
        self.assertEqual(audit.get(after, "resettled", HIGH), "1")
        self.assertEqual(audit.get(after, "population", HIGH), "7")
        self.assertEqual(audit.get(after, "displaced", HIGH), "1")
        self.assertEqual(audit.population_total(after), audit.population_total(before))
        raw = self.raw("town_greyhaven", failed=True)
        set_field(raw, "displaced", (GREY,), "2")
        set_field(raw, "displaced_hunger", (GREY,), "3")
        set_field(raw, "stock", ("town_greyhaven", "grain"), "0")
        game, audit, before = self.start(raw)
        after, _ = self.command(game, audit, before, "settle_day",
                                allocation="farm", ration="normal")
        self.assertEqual(audit.get(after, "displaced_deaths", GREY), "1")
        self.assertEqual(audit.get(after, "civilian_deaths", GREY), "0")
        self.assertEqual(audit.population_total(after), audit.population_total(before)-1)

    def test_peace_demobilization_and_commission_mobilization(self):
        raw = self.raw()
        for f, g in (("crown", "house_north"), ("house_north", "crown")):
            set_field(raw, "pact", (f, g), True)
        game, audit, before = self.start(raw)
        self.assertNotIn("recruit", self.menu(game, before))
        self.assertIn("demobilize", self.menu(game, before))
        after, _ = self.command(game, audit, before, "demobilize")
        self.assertEqual(audit.get(after, "population", HIGH), "7")
        self.assertEqual(audit.population_total(before), audit.population_total(after))

        raw = self.raw()
        set_field(raw, "commission", (A,), "offered")
        set_field(raw, "commission_goal", (A,), GREY)
        set_field(raw, "stock", (A, "grain"), "16")
        game, audit, before = self.start(raw)
        self.assertIn("recruit", self.menu(game, before))
        self.assertNotIn("demobilize", self.menu(game, before))
        after, _ = self.command(game, audit, before, "recruit")
        self.assertEqual(audit.get(after, "strength", A), "3")
        self.assertEqual(audit.get(after, "population", HIGH), "5")
        self.assertEqual(audit.population_total(before), audit.population_total(after))

    def test_inactive_company_can_prepare_reconnaissance(self):
        raw = self.raw()
        set_field(raw, "strength", (A,), "0")
        set_field(raw, "recon_requested", (A,), True)
        set_field(raw, "recon_goal", (A,), GREY)
        game, audit, before = self.start(raw)
        choices = game.decisions(before, A)
        self.assertIn("recruit", self.menu(game, before))
        self.assertEqual(game.autonomous_choice(before, choices, rng=Random(7)).name, "recruit")
        after, _ = self.command(game, audit, before, "recruit")
        self.assertEqual(audit.get(after, "strength", A), "1")
        self.assertTrue(audit.get(after, "recon_requested", A))

    def test_supply_budget_and_civilian_reserve(self):
        raw = self.raw()
        set_field(raw, "commission", (A,), "offered")
        set_field(raw, "commission_goal", (A,), GREY)
        set_field(raw, "stock", (A, "grain"), "5")
        game, audit, state = self.start(raw)
        self.assertNotIn("accept_commission", self.menu(game, state))
        set_field(raw, "stock", (A, "grain"), "12")
        game, audit, state = self.start(raw)
        self.assertIn("accept_commission", self.menu(game, state))
        set_field(raw, "stock", ("town_highcourt", "grain"), "6")
        game, audit, state = self.start(raw)
        self.assertNotIn("buy_provisions", self.menu(game, state))
        self.assertNotIn("requisition", self.menu(game, state))

    def test_autonomous_population_ledger(self):
        game, audit, initial = self.start(self.raw("town_highcourt", days=90))
        deaths = 0

        def check(event):
            nonlocal deaths
            before, after = event.before, event.after
            audit.audit_politics(event)
            if audit.get(before, "role", event.command.actor) == "settlement":
                s = audit.get(before, "agent_settlement", event.command.actor)
                deaths += int(audit.get(after, "civilian_deaths", s))
                deaths += int(audit.get(after, "displaced_deaths", s))
            if event.command.name == "attack_company":
                deaths += 1

        state, report = simulate(game, rounds=1000, seed=7, on_step=check)
        self.assertTrue(report["finished"])
        self.assertEqual(report["activations"], 678)
        self.assertEqual(audit.population_total(state), audit.population_total(initial)-deaths)

    def test_matched_experiments_and_diverse_geography(self):
        def world(seed, geography, phase=5):
            return specification(configuration("miniature", days=7, seed=seed,
                                               geography=geography),
                                 phase=phase, modular=False)
        self.assertEqual(world(7, "legacy"), world(19, "legacy"))
        worlds = [world(i, "shuffled") for i in (7, 11, 19, 23)]
        fingerprints = {(tuple(w["fields"]["settlement_region"]["initial"]),
                         tuple(w["fields"]["terrain"]["initial"])) for w in worlds}
        self.assertEqual(len(fingerprints), 4)
        self.assertEqual(world(7, "shuffled"), worlds[0])
        self.assertEqual(world(7, "shuffled", 6)["fields"]["settlement_region"],
                         worlds[0]["fields"]["settlement_region"])
        base = dict(size="miniature", days=7, world_seed=7, seed=7,
                    variant="baseline", failed_harvests=[], closed_roads=[], initial_overrides=[])
        candidate = base | {"phase": 6, "variant": "sustainable"}
        peace = candidate | {"variant": "peace", "compare_to": "sustainable",
                             "initial_overrides": [
                                 {"field": "pact", "args": ["crown", "house_north"], "value": True},
                                 {"field": "pact", "args": ["house_north", "crown"], "value": True}]}
        with TemporaryDirectory() as output:
            results = [run_case(c, output, events=False) for c in (base, candidate, peace)]
            report = summarize(results)
            pairs = {p["variant"]: p for p in report["paired_deltas"]}
            self.assertEqual(pairs["sustainable"]["baseline_phase"], 5)
            self.assertEqual(pairs["peace"]["baseline_phase"], 6)
            self.assertEqual(pairs["peace"]["baseline_variant"], "sustainable")
            self.assertEqual(report["unmatched_interventions"], [])
