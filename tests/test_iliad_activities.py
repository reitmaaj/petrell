"""Regression specifications for the activity model."""
import unittest
from petrell import Atom
from examples.iliad.scenario import load_game, decision

def step(state, engine, event):
    snap = engine.evaluate(state)
    transition = next(t for t in snap.options() if decision(t) == event)
    after = snap.apply((transition,))
    ack = engine.evaluate(after)
    return ack.apply(ack.options())

class ActivityTests(unittest.TestCase):
    def test_duel_reserves_both_participants(self):
        state, engine = load_game()
        state = step(state, engine, ("hector","challenge","ajax"))
        self.assertEqual(state[Atom("available",("hector",))],0)
        self.assertEqual(state[Atom("available",("ajax",))],0)
        events = {decision(t) for t in engine.evaluate(state).options()}
        self.assertNotIn(("hector","visit_family","andromache"),events)
        self.assertNotIn(("hector","begin_assault","plain"),events)
        state = step(state, engine, ("ajax","accept_duel","hector"))
        # A duel now requires actual exchanges before a world outcome.
        for event in (("hector","cast_spear","ajax"),
                      ("ajax","ward_spear","hector"),
                      ("ajax","close_distance","hector"),
                      ("hector","strike_shield","ajax"),
                      ("ajax","strike_shield","hector"),
                      ("hector","continue_duel","ajax"),
                      ("ajax","prevail","hector")):
            state = step(state, engine, event)
        state = step(state, engine, ("ajax","win_duel","hector"))
        self.assertEqual(state[Atom("available",("hector",))],1)
        self.assertEqual(state[Atom("available",("ajax",))],1)
        self.assertIn(("hector","visit_family","andromache"),
                      {decision(t) for t in engine.evaluate(state).options()})

    def test_operation_consumes_endurance_and_stores(self):
        state, engine = load_game()
        state = step(state,engine,("hector","begin_assault","plain"))
        self.assertEqual(state[Atom("stores",("trojan",7))],1)
        for remaining in (2,1,0):
            state = step(state,engine,("hector","press_assault","plain"))
            self.assertEqual(state[Atom("operation",("hector","trojan","plain",remaining))],1)
        state = step(state,engine,("hector","end_operation","plain"))
        self.assertEqual(state[Atom("watch",(1,))],1)
        self.assertEqual(state[Atom("available",("hector",))],1)
        self.assertEqual(state[Atom("strength",("achaean",9))],1)
        self.assertEqual(state[Atom("operation_ready",())],1)

if __name__ == "__main__":
    unittest.main()
