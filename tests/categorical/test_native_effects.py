"""Differential native expression and effect acceptance against Python."""
import unittest

from examples.categorical.interregnum.generate import configuration, specification
from petrell.categorical import Game
from petrell.categorical.simulation import simulate


class ReferenceEffectsGame(Game):
    def _new_evaluator(self, values, previous=None):
        # Disable the native fragment interpreter before constructing any
        # evaluator, including the initial managed-memory refresh.
        self._plan.native_expressions = None
        return super()._new_evaluator(values, previous)

    def _apply(self, state, evaluator, outcome, row, *, evaluated=False):
        return self._apply_reference(state, evaluator, outcome, row, evaluated=evaluated)


def run(cls, raw, seed):
    game = cls.compile(raw)
    trace = []

    def record(event):
        trace.append((event.command.symbolic, event.outcome, event.after.values))

    state, report = simulate(game, rounds=100000, seed=seed, on_step=record)
    return state.values, report, trace


class NativeMechanicsTests(unittest.TestCase):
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
