import copy
import importlib.util
import json
from pathlib import Path
import unittest

from petrell.mechanics import Session, MechanicsError, Inconclusive


ROOT = Path(__file__).resolve().parents[1]
HAS_ROSETTA = importlib.util.find_spec("rosetta_parser") is not None


@unittest.skipUnless(HAS_ROSETTA, "optional Rosetta checkout")
class RealizedTests(unittest.TestCase):
    def setUp(self):
        from petrell.rosetta_realized import load
        self.path = ROOT / "examples/rosetta/realized_lock/game.json"
        self.engine = load(self.path)

    def test_discover_admit_execute_and_restore(self):
        e = self.engine
        s = Session.start(e)
        before = s.state
        self.assertEqual(e.decisions(before, "player"), ("learn_unlock",))
        self.assertEqual(e.discover("lock", ["PostMode", "PostKey"], ["PreMode", "Key"]),
                         (frozenset({"Key"}),))
        with self.assertRaises(MechanicsError):
            e.admit_relation(before, "lock", ["PreMode", "Key"], ["PostMode", "PostKey"])
        with self.assertRaises(MechanicsError):
            s.act("player", "unlock")
        self.assertEqual(s.state, before)
        s.act("player", "learn_unlock")
        self.assertEqual(s.state.values, before.values)
        self.assertEqual(e.decisions(s.state, "player"), ("unlock",))
        snap = json.loads(json.dumps(e.snapshot(s.state)))
        self.assertEqual(e.restore(snap), s.state)
        s.act("player", "unlock")
        self.assertEqual(e.observe(s.state, "player")["values"],
                         {"key": "spent", "mode": "opened"})
        self.assertIsNone(e.turn(s.state))
        self.assertEqual(e.decisions(s.state, "player"), ())

    def test_out_of_domain_and_forged_admission(self):
        e = self.engine
        initial = e.initialize()
        learned = e.admit_relation(initial, "lock", ["Key"], ["Key", "PostMode", "PostKey"])
        snap = json.loads(json.dumps(e.snapshot(learned)))
        snap["values"] = {"key": "spent", "mode": "jammed"}
        # A trusted restored state outside the table domain admits no transition.
        blocked = e.restore(snap)
        self.assertEqual(e.decisions(blocked, "player"), ())
        snap["admitted"] = [["lock", [["PreMode"], ["PostMode"]]]]
        with self.assertRaises(MechanicsError):
            e.restore(snap)

    def test_inconsistent_base_theory_and_nondeterminism_rejected(self):
        from petrell.rosetta_realized import Engine
        spec = json.loads(self.path.read_text())
        with self.assertRaises(MechanicsError):
            Engine(spec, {"lock": "PreMode, Key ~ PostMode, PostKey"})
        altered = copy.deepcopy(spec)
        altered["actions"][1]["inputs"] = {"PreMode": "mode"}
        with self.assertRaises(MechanicsError):
            Engine(altered, {"lock": "Key ~ Key"})

    def test_admission_is_local_to_contract(self):
        from petrell.rosetta_realized import Engine
        spec = json.loads(self.path.read_text())
        spec["contracts"]["other"] = copy.deepcopy(spec["contracts"]["lock"])
        other = copy.deepcopy(spec["actions"][1])
        other.update(id="other_unlock", contract="other")
        spec["actions"].append(other)
        e = Engine(spec, {"lock": "Key ~ Key", "other": "Key ~ Key"})
        state = e.admit_relation(e.initialize(), "lock", ["Key"], ["Key", "PostMode", "PostKey"])
        self.assertEqual(e.decisions(state, "player"), ("unlock",))


if __name__ == "__main__":
    unittest.main()
