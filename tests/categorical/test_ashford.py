import json
from pathlib import Path
from random import Random
import unittest

from petrell.categorical import Game, SpecificationError, compile_specification
from petrell.categorical.replay import replay
from petrell.categorical.__main__ import play

ROOT = Path(__file__).resolve().parents[2] / "examples" / "categorical" / "ashford"


def load(path):
    return json.loads((ROOT / path).read_text())


class AshfordTests(unittest.TestCase):
    def test_two_runthroughs(self):
        for name, count in (("repair_first", 13), ("risky_crossing", 15)):
            with self.subTest(name=name):
                game = Game.compile(load("game.json"))
                result = replay(game, load("runthroughs/" + name + ".json"))
                self.assertEqual(len(result.events), count)
                self.assertTrue(game.finished(result.state))
                self.assertFalse(any(f.startswith("quest(") for f in
                                     game.observe(result.state, "traveller").facts))
                self.assertEqual(game.decisions(result.state, "traveller"), ())
                path = result.events[0].arrow
                for event in result.events[1:]:
                    path = event.arrow @ path
                self.assertTrue(path.cod.same(game.paths.vertex(result.state.values)))

    def test_public_predicate_export_cannot_leak(self):
        raw = load("game.json")
        raw["fields"]["condition"]["visibility"] = "hidden"
        with self.assertRaises(SpecificationError):
            compile_specification(raw)
        raw = load("game.json")
        raw["visible_predicates"].append("quest")
        with self.assertRaises(SpecificationError):
            compile_specification(raw)

    def test_script_cannot_forge_decisions(self):
        game = Game.compile(load("game.json"))
        script = load("runthroughs/repair_first.json")
        script["steps"][0]["arguments"]["item"] = "timber"
        with self.assertRaises(SpecificationError):
            replay(game, script)

    def test_initial_menu_and_no_duplicate_frames(self):
        game = Game.compile(load("game.json"))
        frames = []

        class Session:
            def display(self, frame, write):
                frames.append(frame)

        # Select a legal first command, then quit at the next menu.
        answers = iter(("1", "q"))
        play(game, humans={"traveller"}, rounds=5, rng=Random(0),
             session=Session(), read=lambda _: next(answers), write=lambda _: None)
        self.assertEqual(len(frames), 2)
        self.assertEqual([f.epoch for f in frames], [0, 1])
        self.assertTrue(all(f.kind == "categorical_decision" for f in frames))
        self.assertTrue(frames[1].derived)
        self.assertTrue(frames[1].options)


if __name__ == "__main__":
    unittest.main()
