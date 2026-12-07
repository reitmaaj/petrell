import unittest
from petrell import Atom
from examples.iliad.scenario import load_game, decision
from examples.iliad.policy import purposes, progress_view, Purpose
from examples.iliad.agency import authority
from examples.iliad.scheduling import ActivitySpec, activity

class DeclarativeCognitionTests(unittest.TestCase):
    def test_initial_goals_and_authority(self):
        state, engine = load_game()
        snap = engine.evaluate(state)
        self.assertIn(("war","trojan"), {(p.name,p.target) for p in purposes(snap,"hector")})
        self.assertEqual(state[Atom("event_authority",("prevail","world"))],1)
        self.assertEqual(state[Atom("affect",("achilles","honour",0))],1)

    def test_declarative_progress_and_activity(self):
        state, engine = load_game()
        snap = engine.evaluate(state)
        self.assertEqual(progress_view(snap)(Purpose("protect","astyanax",8),"hector"),3)
        authorities = {a.args[0]:a.args[1] for a in state if a.name == "event_authority"}
        self.assertEqual(authority(("hector","prevail","ajax"),authorities),"world")
        self.assertEqual(authority(("hector","cast_spear","ajax"),authorities),"character")
        transition = next(t for t in snap.options() if decision(t)==("hector","challenge","ajax"))
        self.assertEqual(activity(transition,decision,ActivitySpec.from_state(state)),
                         ("meeting","ajax","hector"))

    def test_appraisal_is_atomic_and_speculative(self):
        state, engine = load_game()
        # A minimal pre-state for the actual seize rule.
        state[Atom("compensation_due",("agamemnon",))] = 1
        snap = engine.evaluate(state)
        t = next(t for t in snap.options() if decision(t)==("agamemnon","seize","achilles"))
        after = snap.apply((t,))
        self.assertEqual(after[Atom("affect",("achilles","honour",3))],1)
        self.assertEqual(after[Atom("affect",("achilles","honour",0))],0)
        self.assertEqual(state[Atom("affect",("achilles","honour",0))],1)
        self.assertIn(("honour","agamemnon",15), {(p.name,p.target,p.strength) for p in purposes(engine.evaluate(after),"achilles")})

if __name__ == "__main__":
    unittest.main()
