import importlib.util
import unittest
from pathlib import Path

from petrell.mechanics import Inconclusive, MechanicsError
from petrell.representation import discover


class FiniteEngine:
    identity = "finite-test-v1"
    def initialize(self): return ("0", "0")
    def turn(self, state): return "a" if state != ("1", "1") else None
    def decisions(self, state, actor):
        return tuple(str(i) for i in range(2) if state[i] == "0")
    def advance(self, state, actor, decision):
        after = list(state)
        after[int(decision)] = "1"
        return tuple(after)
    def snapshot(self, state): return list(state)
    def restore(self, snapshot): return tuple(snapshot)


class RepresentationTests(unittest.TestCase):
    def test_exact_minimal_codec_and_bounded_traversal(self):
        e = FiniteEngine()
        features = {"A": lambda e,s: s[0], "B": lambda e,s: s[1],
                    "Parity": lambda e,s: str(int(s[0]) ^ int(s[1]))}
        a = discover(e, e.initialize(), features)
        self.assertEqual(a.states, 4)
        self.assertEqual(a.edges, 4)
        self.assertEqual(set(a.representations),
            {frozenset(("A","B")), frozenset(("A","Parity")), frozenset(("B","Parity"))})
        codec = a.codec(["A","Parity"])
        for state in [("0","0"), ("0","1"), ("1","0"), ("1","1")]:
            self.assertEqual(codec.decode(e, codec.encode(e, state)), state)
        with self.assertRaises(MechanicsError):
            a.codec(["A"])
        with self.assertRaises(Inconclusive):
            discover(e, e.initialize(), features, max_states=3)


HAS_BOTH = (importlib.util.find_spec("rosetta_parser") is not None
            and importlib.util.find_spec("proteus_bootstrap") is not None)


@unittest.skipUnless(HAS_BOTH, "optional Proteus and Rosetta checkouts")
class NativeRepresentationTests(unittest.TestCase):
    def test_nim_discovery(self):
        from examples.heterogeneous.representation.run import analyze
        from petrell.representation import STATE
        engine, result = analyze()
        self.assertEqual(result.representations, (frozenset({"Actor","Pile"}),))
        diagram = result.rosetta_diagram()
        self.assertTrue(diagram.equivalent(["Actor","Pile"], [STATE]))
        self.assertFalse(diagram.equivalent(["Pile"], [STATE]))
        codec = result.codec(["Actor","Pile"])
        s = engine.initialize()
        self.assertEqual(codec.decode(engine, codec.encode(engine, s)), s)


if __name__ == "__main__":
    unittest.main()
