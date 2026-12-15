from collections import deque
import importlib.util
from pathlib import Path
import unittest

from petrell.mechanics import MechanicsError


ROOT = Path(__file__).resolve().parents[1]
HAS_BOTH = (importlib.util.find_spec("rosetta_parser") is not None
            and importlib.util.find_spec("proteus_bootstrap") is not None)


@unittest.skipUnless(HAS_BOTH, "optional Proteus and Rosetta checkouts")
class ComparativeNimTests(unittest.TestCase):
    def test_complete_reachable_graph(self):
        from petrell.proteus import load as proteus
        from petrell.rosetta_realized import load as rosetta
        p = proteus(ROOT / "examples/proteus/nim/game.proteus")
        r = rosetta(ROOT / "examples/rosetta/nim/game.json")
        queue = deque([(p.initialize(), r.initialize())])
        seen = set()
        edges = 0

        def public_p(s, actor):
            turn, tokens, winner = p.observe(s, actor)
            return {"actor": turn, "pile": str(len(tokens)), "winner": winner or "none"}

        def public_r(s, actor):
            return r.observe(s, actor)["values"]

        while queue:
            ps, rs = queue.popleft()
            if (ps, rs) in seen:
                continue
            seen.add((ps, rs))
            actor = p.turn(ps)
            self.assertEqual(actor, r.turn(rs))
            for observer in ("white", "black"):
                self.assertEqual(public_p(ps, observer), public_r(rs, observer))
                self.assertEqual(p.decisions(ps, observer), r.decisions(rs, observer))
            if actor is None:
                continue
            for move in ("1", "2", "3"):
                if move not in p.decisions(ps, actor):
                    for engine, state in ((p, ps), (r, rs)):
                        with self.assertRaises(MechanicsError):
                            engine.advance(state, actor, move)
                    continue
                edges += 1
                queue.append((p.advance(ps, actor, move), r.advance(rs, actor, move)))
        # Every distinct normalized state from an independent finite oracle.
        expected = set()
        def visit(pile, actor, winner="none"):
            key = (pile, actor, winner)
            if key in expected:
                return
            expected.add(key)
            if pile:
                for n in (1, 2):
                    if n <= pile:
                        visit(pile-n, "black" if actor == "white" else "white",
                              actor if pile == n else "none")
        visit(5, "white")
        self.assertEqual(len(seen), len(expected))
        self.assertGreater(edges, 0)
        self.assertEqual({(int(public_r(rs, "white")["pile"]),
                           public_r(rs, "white")["actor"],
                           public_r(rs, "white")["winner"]) for _, rs in seen}, expected)


if __name__ == "__main__":
    unittest.main()
