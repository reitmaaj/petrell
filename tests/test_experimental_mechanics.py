"""Optional engines: run with the two upstream checkouts on PYTHONPATH."""
import importlib.util
import json
from pathlib import Path
import unittest

from petrell.mechanics import MechanicsError, Inconclusive, Session

ROOT = Path(__file__).resolve().parents[1]
HAS_PROTEUS = importlib.util.find_spec("proteus_bootstrap") is not None
HAS_ROSETTA = importlib.util.find_spec("rosetta_parser") is not None


@unittest.skipUnless(HAS_PROTEUS, "optional Proteus checkout")
class ProteusTests(unittest.TestCase):
    def setUp(self):
        from petrell.proteus import load
        self.engine = load(ROOT / "examples/proteus/nim/game.proteus")

    def test_native_complete_game(self):
        s = Session.start(self.engine)
        for actor, choice, count in [
                ("white", "2", 3), ("black", "2", 1), ("white", "1", 0)]:
            self.assertEqual(self.engine.turn(s.state), actor)
            self.assertEqual(self.engine.decisions(s.state, actor),
                             ("1", "2") if count != 0 else ("1",))
            s.act(actor, choice)
            self.assertEqual(len(self.engine.observe(s.state, actor)[1]), count)
        self.assertIsNone(self.engine.turn(s.state))
        self.assertEqual(self.engine.observe(s.state, "white")[2], "white")

    def test_rejection_and_snapshot(self):
        s = Session.start(self.engine)
        before = s.state
        for actor, move in [("black", "1"), ("white", "3")]:
            with self.assertRaises(MechanicsError):
                s.act(actor, move)
            self.assertEqual(s.state, before)
        s.act("white", "2")
        snap = json.loads(json.dumps(self.engine.snapshot(s.state)))
        self.assertEqual(self.engine.restore(snap), s.state)
        snap["engine"] = "other"
        with self.assertRaises(MechanicsError):
            self.engine.restore(snap)

    def test_budget_not_rejection(self):
        from petrell.proteus import Engine
        src = (ROOT / "examples/proteus/nim/game.proteus").read_text()
        with self.assertRaises(Inconclusive):
            Engine(src, limit=1).initialize()


@unittest.skipUnless(HAS_ROSETTA, "optional Rosetta checkout")
class RosettaTests(unittest.TestCase):
    def setUp(self):
        from petrell.rosetta import load
        self.engine = load(ROOT / "examples/rosetta/detective/game.json")

    def test_inference_drives_menu(self):
        s = Session.start(self.engine)
        for action, atom in [("search_registry", "Identity"),
                             ("read_case", "Motive"),
                             ("interview_witness", "Accusation")]:
            self.assertEqual(self.engine.decisions(s.state, "detective"), (action,))
            s.act("detective", action)
            obs = self.engine.observe(s.state, "detective")
            self.assertIn(atom, obs["reconstructible"])
            self.assertNotIn(atom, obs["acquired"])
        self.assertIsNone(self.engine.turn(s.state))

    def test_no_privileged_observation_or_illegal_acquisition(self):
        s = Session.start(self.engine)
        with self.assertRaises(MechanicsError):
            self.engine.observe(s.state, "other")
        with self.assertRaises(MechanicsError):
            s.act("detective", "read_case")
        self.assertEqual(s.state, self.engine.initial)
        s.act("detective", "search_registry")
        snap = json.loads(json.dumps(self.engine.snapshot(s.state)))
        self.assertEqual(self.engine.restore(snap), s.state)
        snap["state"] = []
        with self.assertRaises(MechanicsError):
            self.engine.restore(snap)


if __name__ == "__main__":
    unittest.main()
