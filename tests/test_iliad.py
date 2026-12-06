import unittest
from petrell import Atom
from examples.iliad.scenario import load_game, run, decision

class IliadTests(unittest.TestCase):
    def test_initial_options(self):
        state, engine = load_game()
        options = engine.evaluate(state).options()
        self.assertIn(("chryses","supplicate","agamemnon"), [decision(t) for t in options])
        self.assertEqual(state[Atom("life", ("hector","alive"))], 1)

    def test_reproducibility(self):
        self.assertEqual(run(7, 30), run(7, 30))

    def test_life_conservation(self):
        state, events = run(7, 150)
        for p in ("achilles", "patroclus", "hector"):
            self.assertEqual(sum(state[Atom("life",(p,s))] for s in ("alive","dead")), 1)
        self.assertTrue(events)
