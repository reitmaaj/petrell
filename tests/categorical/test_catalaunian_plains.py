import json
from pathlib import Path
import unittest

from petrell.categorical import Game
from petrell.categorical.board import expand_board, render_board
from petrell.categorical.replay import replay

ROOT = Path(__file__).resolve().parents[2] / "examples" / "categorical" / "catalaunian_plains"


def load(path):
    return json.loads((ROOT / path).read_text())


class CatalaunianTests(unittest.TestCase):
    def test_matched_coalitions_and_board(self):
        raw = load("game.json")
        spec = expand_board(raw, 100000)
        self.assertEqual(len(spec["types"]["Zone"]), 63)
        self.assertEqual(len(spec["types"]["Unit"]), 12)
        kinds = spec["fields"]["kind"]["initial"]
        self.assertEqual(sorted(kinds[::2]), sorted(kinds[1::2]))
        positions = spec["fields"]["position"]["initial"]
        for a, b in zip(positions[::2], positions[1::2]):
            q, r = map(int, a[1:].split("_"))
            self.assertEqual(b, f"h{8-q:02d}_{6-r:02d}")
        self.assertNotIn("toward", spec["fields"])
        self.assertEqual(len(spec["fields"]["distance"]["initial"]), 63 ** 2)

    def test_restricted_runthrough(self):
        raw = load("game.json")
        game = Game.compile(raw)
        script = load("runthroughs/ridge_battle.json")
        result = replay(game, script, viewer="aetius")
        self.assertTrue(game.finished(result.state))
        self.assertEqual(len(result.events), len(script["steps"]))
        self.assertIn('battle_result("aetius")',
                      game.observe(result.state, "aetius").facts)
        for event in result.events:
            if event.command.actor in ("attila", "gepid_foot", "ostrogoth_horse",
                                        "hun_scouts", "gepid_reserve", "hun_bows", "hun_horse"):
                self.assertEqual(event.visible_to("aetius"), ())
        observation = game.observe(game.initial_state(), "aetius")
        self.assertIn('report_destination("aetius","gepid_foot","unknown")',
                      observation.facts)
        self.assertIn("Contacts", render_board(raw["board"], observation))
