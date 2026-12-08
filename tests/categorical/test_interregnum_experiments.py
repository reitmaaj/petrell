"""Phase-six instrumentation must not change the authoritative execution."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from examples.categorical.interregnum.experiments.diagnostics import Diagnostics
from examples.categorical.interregnum.experiments.lifecycles import Lifecycles
from examples.categorical.interregnum.experiments.report import summarize
from examples.categorical.interregnum.experiments.runner import (
    ROOT, build_world, case_id, expand_suite, run_case, validate_case)
from petrell.categorical import Game
from petrell.categorical.simulation import digest, simulate


def case(**changes):
    return validate_case(dict(size="miniature", days=7, world_seed=7, seed=7,
                              variant="baseline", failed_harvests=[], closed_roads=[],
                              initial_overrides=[]) | changes)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


class ExperimentTests(unittest.TestCase):
    def test_instrumented_equivalence_and_exact_journal(self):
        c = case()
        _, plain = simulate(Game.compile(build_world(c)), rounds=1000, seed=c["seed"])
        with TemporaryDirectory() as output:
            result = run_case(c, output, rounds=1000, provenance={"git_head": "test"})
            p = Path(output) / case_id(c)
            report = result["simulation"]
            for key in ("activations", "admitted", "commands", "outcomes", "final_digest", "history"):
                self.assertEqual(report[key], plain[key], key)
            self.assertEqual(result["audited_activations"], report["activations"])
            self.assertTrue(report["finished"])
            self.assertEqual(result["metadata"]["specification_sha256"],
                             sha256((p / "world.json").read_bytes()).hexdigest())
            saved = Game.compile(json.loads((p / "world.json").read_text()))
            initial = saved.initial_state()
            self.assertEqual(digest(initial), result["metadata"]["initial_digest"])
            values = [list(v) for v in initial.values]
            fields = {f.name: (i, f) for i, f in enumerate(saved.spec.fields)}
            events = rows(p / "events.jsonl")
            self.assertEqual(len(events), report["activations"])
            for index, event in enumerate(events, 1):
                self.assertEqual(event["revision"], index)
                for name, args, old, new in event["changes"]:
                    i, f = fields[name]
                    offset = 0
                    for typ, arg in zip(f.args, args):
                        offset = offset * saved.spec.size(typ) + saved.spec.encode(typ, arg)
                    self.assertEqual(saved.spec.decode(f.returns, values[i][offset]), old)
                    values[i][offset] = saved.spec.encode(f.returns, new)
            self.assertEqual(digest(SimpleNamespace(values=values)), report["final_digest"])
            daily = rows(p / "daily.jsonl")
            self.assertEqual([x["day"] for x in daily], list(range(8)))
            self.assertTrue(all(x["money"] == daily[0]["money"] for x in daily))
            self.assertTrue(all(not x["partial"] for x in daily))
            self.assertEqual(daily[-1]["revision"], report["activations"])
            episodes = rows(p / "lifecycles.jsonl")
            self.assertEqual(len({x["id"] for x in episodes}), len(episodes))
            self.assertTrue(all(x["ended_revision"] >= x["started_revision"] for x in episodes))
            self.assertTrue(all(x["status"] for x in episodes))
            with self.assertRaises(FileExistsError):
                run_case(c, output, rounds=1000)

    def test_budget_and_disabled_audit_and_journal(self):
        c = case()
        with TemporaryDirectory() as output:
            result = run_case(c, output, rounds=1, audit=False, events=False)
            p = Path(output) / case_id(c)
            self.assertFalse(result["simulation"]["finished"])
            self.assertEqual(result["audited_activations"], 0)
            self.assertFalse((p / "events.jsonl").exists())
            daily = rows(p / "daily.jsonl")
            self.assertEqual(len(daily), 2)
            self.assertTrue(daily[-1]["partial"])
            self.assertEqual(daily[-1]["revision"], 1)
            self.assertTrue(all(x["reason"] == "activation_budget"
                                for x in rows(p / "lifecycles.jsonl")))
            self.assertEqual(summarize([result])["incomplete_cases"], [case_id(c)])

    def test_suite_expansion_and_holdout(self):
        suites = {p.stem: expand_suite(json.loads(p.read_text()))
                  for p in (ROOT / "suites").glob("*.json")}
        self.assertEqual(len(suites["smoke"]), 12)
        self.assertEqual(len(suites["baseline"]), 32)
        self.assertEqual(len(suites["longitudinal"]), 48)
        self.assertEqual(len(suites["perturbations"]), 80)
        train = {c["world_seed"] for c in suites["longitudinal"]}
        held = {c["world_seed"] for c in suites["holdout"]}
        self.assertFalse(train & held)
        for group in suites.values():
            self.assertEqual(len(group), len({case_id(c) for c in group}))
        with self.assertRaises(ValueError):
            case(days=1080)

    def test_interventions_and_matched_reporting(self):
        baseline = case()
        changed = case(variant="treasury", initial_overrides=[
            {"field": "money", "args": ["council_crown"], "value": "0"}])
        raw, perturbed = build_world(baseline), build_world(changed)
        expected = deepcopy(raw)
        i = raw["types"]["Agent"].index("council_crown")
        expected["fields"]["money"]["initial"][i] = "0"
        self.assertEqual(perturbed, expected)
        with TemporaryDirectory() as output:
            a = run_case(baseline, output, audit=True, events=False)
            b = run_case(changed, output, audit=True, events=False)
            result = summarize([a, b])
            self.assertEqual(len(result["paired_deltas"]), 1)
            self.assertEqual(result["paired_deltas"][0]["n"], 1)
            self.assertEqual(result["unmatched_interventions"], [])
            self.assertEqual(summarize([b])["unmatched_interventions"], [case_id(changed)])
            with self.assertRaises(ValueError):
                summarize([a, a])

    def test_trade_episode_uses_actual_successful_outcome(self):
        patches = [
            ("turn", [], "alden"), ("location", ["alden"], "r01_01"),
            ("mission", ["alden"], "delivering"), ("market_goal", ["alden"], "greyhaven"),
            ("cargo", ["alden"], "2"), ("cargo_cost", ["alden"], "4"),
            ("money", ["alden"], "12"), ("stock", ["town_greyhaven", "grain"], "4"),
        ]
        for blocked in (False, True):
            with self.subTest(blocked=blocked):
                c = case(initial_overrides=[{"field": k, "args": a, "value": v}
                                             for k, a, v in patches + [
                                                 ("market_restricted", ["greyhaven"], blocked)]])
                game = Game.compile(build_world(c))
                state = game.initial_state()
                emitted = []
                life = Lifecycles(game.spec, state, emitted.append)
                decision = next(d for d in game.decisions(state, "alden") if d.name == "sell_cargo")
                state, event = game.execute(state, decision)
                life.step(event)
                life.finish(state)
                trade = next(x for x in emitted if x["kind"] == "trade")
                self.assertEqual(trade["status"], "unresolved" if blocked else "fulfilled")
                self.assertEqual(trade["actor_activations"], 1)
                self.assertEqual(trade["money_received"], 0 if blocked else 5)
                self.assertEqual(event.outcome, "sale_refused" if blocked else "sold")

    def test_reversal_window(self):
        game = Game.compile(build_world(case()))
        diagnostics = Diagnostics(game.spec, game.initial_state(), reversal_window=14)
        diagnostics.change("goal", "a", "x", "y", 1)
        diagnostics.change("goal", "a", "y", "x", 5)
        diagnostics.change("goal", "a", "x", "y", 25)
        diagnostics.change("goal", "b", "x", "y", 26)
        diagnostics.change("goal", "b", "y", "y", 27)
        self.assertEqual(diagnostics.changes["goal"], 4)
        self.assertEqual(diagnostics.reversals["goal"], 1)
