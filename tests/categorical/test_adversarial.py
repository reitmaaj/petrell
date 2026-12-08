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
        s = g.initial_state()
        rng = Random(7)
        for pile in range(12, 0, -1):
            menu = g.decisions(s, g.current_controller(s))
            graph = g.paths.graph_size()
            cmd, r = ai.choose(s, menu)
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
