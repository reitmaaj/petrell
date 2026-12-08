import json
from pathlib import Path
from random import Random
import unittest

from cat89 import has_openspiel
from petrell.categorical.game import Game
from petrell.categorical.adversarial import Adversarial
from petrell.categorical.schema import SpecificationError


def model():
    return json.loads(Path("examples/categorical/nim/game.json").read_text())


class AdversarialTests(unittest.TestCase):
    def test_all_reachable_piles(self):
        g = Game.compile(model())
        ai = Adversarial(g, depth=12)
        oracle = Adversarial(g, depth=12, backend="callback")
        s = g.initial_state()
        rng = Random(7)
        for pile in range(12, 0, -1):
            menu = g.decisions(s, g.current_controller(s))
            graph = g.paths.graph_size()
            cmd, r = ai.choose(s, menu)
            other, expected = oracle.choose(s, menu)
            self.assertEqual((cmd.symbolic, r.value), (other.symbolic, expected.value))
            self.assertIn(cmd, menu)
            self.assertEqual(r.value, 1 if pile % 3 else -1)
            if pile % 3:
                self.assertEqual(dict(cmd.arguments)["n"], str(pile % 3))
            self.assertEqual(g.paths.graph_size(), graph)
            # Exercise each successive pile regardless of optimal action.
            s, _ = g.execute(s, menu[0], rng=rng)
        self.assertTrue(g.finished(s))

    @unittest.skipUnless(has_openspiel(), "optional provider")
    def test_openspiel(self):
        g = Game.compile(model())
        s = g.initial_state()
        menu = g.decisions(s, "white")
        a, r = Adversarial(g, provider="openspiel", depth=12).choose(s, menu)
        self.assertIn(a, menu)
        self.assertEqual(r.value, -1)

    def test_reject_hidden(self):
        raw = model()
        raw["fields"]["pile"]["visibility"] = "hidden"
        with self.assertRaises(SpecificationError):
            Game.compile(raw)

    def test_postcondition(self):
        raw = model()
        raw["decisions"]["take"]["ensures"] = [
            "not", ["eq", ["get", "pile"], ["const", "Pile", "11"]]]
        g = Game.compile(raw)
        s = g.initial_state()
        menu = g.decisions(s, "white")
        self.assertEqual([dict(c.arguments)["n"] for c in menu], ["2"])
        ai = Adversarial(g, depth=2)
        c, _ = ai.choose(s, menu)
        self.assertIs(c, menu[0])
        after, _ = g.execute(s, c, rng=Random(7))
        self.assertEqual(after.values[0], (10,))

    def test_dead_end(self):
        raw = model()
        raw["search"]["terminal_no_actions"] = True
        raw["decisions"]["take"]["ensures"] = ["const", "Bool", False]
        g = Game.compile(raw)
        s = g.initial_state()
        self.assertTrue(g.finished(s))
        self.assertEqual(g.decisions(s, "white"), ())
        ai = Adversarial(g, depth=2)
        self.assertEqual(ai.program.actions(s.values, s.revision), ())
