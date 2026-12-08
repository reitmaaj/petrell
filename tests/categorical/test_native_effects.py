"""Differential native-effect acceptance against the pre-migration interpreter."""
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game
from petrell.categorical.simulation import simulate


class ReferenceEffectsGame(Game):
    def _apply(self, state, evaluator, outcome, row, *, evaluated=False):
        return self._apply_reference(state, evaluator, outcome, row, evaluated=evaluated)


def run(cls, raw, seed):
    game = cls.compile(raw)
    trace = []

    def record(event):
        trace.append((event.command.symbolic, event.outcome, event.after.values))

    state, report = simulate(game, rounds=100000, seed=seed, on_step=record)
    return state.values, report, trace


class NativeEffectsTests(unittest.TestCase):
    def test_interregnum_trajectories(self):
        for phase in (1, 5, 6):
            with self.subTest(phase=phase):
                raw = specification(configuration("miniature", days=2, seed=7), phase=phase)
                native, nr, nt = run(Game, raw, 7)
                reference, rr, rt = run(ReferenceEffectsGame, raw, 7)
                self.assertTrue(nr["finished"])
                self.assertTrue(rr["finished"])
                self.assertEqual(native, reference)
                self.assertEqual(len(nt), len(rt))
                for a, b in zip(nt, rt):
                    self.assertEqual(a, b)
                for key in ("activations", "admitted", "commands", "outcomes", "final_digest"):
                    self.assertEqual(nr[key], rr[key])
