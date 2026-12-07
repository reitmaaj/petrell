import json
from pathlib import Path
from random import Random
import unittest

from petrell.categorical import Game
from petrell.categorical.presentation import make_frame

ROOT = Path(__file__).resolve().parents[2] / "examples" / "categorical"


def load(name):
    return json.loads((ROOT / name / "game.json").read_text())


class ExampleTests(unittest.TestCase):
    def test_treasure(self):
        game = Game.compile(load("treasure"))
        self.assertTrue(game.verify().proved)
        self.assertTrue(game.explore().proved)

    def test_wumpus_hidden_layout(self):
        raw = load("wumpus")
        game = Game.compile(raw)
        s = game.initial_state()
        commands = game.decisions(s, "hunter")
        frame = make_frame(game.observe(s, "hunter"), commands)
        payload = frame.payload()
        self.assertTrue(all(o["command"] for o in payload["options"]))
        self.assertTrue(all(not o["produces"] for o in payload["options"]))
        self.assertFalse(any(f.atom.startswith(("pit(", "monster(")) for f in frame.state))
        self.assertTrue(game.verify().proved)
        # Another hidden layout with the same observations at room 1.
        raw["fields"]["monster"]["initial"] = [False, False, True, False, False, False]
        other = Game.compile(raw)
        t = other.initial_state()
        self.assertEqual(game.observe(s, "hunter").facts, other.observe(t, "hunter").facts)
        self.assertEqual([x.symbolic for x in commands],
                         [x.symbolic for x in other.decisions(t, "hunter")])

    def test_psyche_competition(self):
        game = Game.compile(load("psyche"))
        s = game.initial_state()
        choices = [game.decisions(s, a)[0] for a in game.players]
        end, events = game.execute_round(s, choices, rng=Random(0))
        self.assertTrue(game.finished(end))
        self.assertEqual([e.outcome for e in events], ["admitted", "denied", "denied"])
        self.assertIn('frustrated("fear",true)', game.observe(end, "fear").facts)
        self.assertNotIn('frustrated("fear",true)', game.observe(end, "honour").facts)

    def test_presentation_wrong_perspective(self):
        game = Game.compile(load("treasure"))
        s = game.initial_state()
        with self.assertRaises(ValueError):
            make_frame(game.observe(s, "alice"), game.decisions(s, "bob"))


if __name__ == "__main__":
    unittest.main()
