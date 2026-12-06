"""Regression tests for the Psyche CLI's public narration."""
import io
import unittest
from contextlib import contextmanager, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from petrell.presentation.frame import Rendering
from petrell.presentation.session import PresentationSession
from examples.psyche import __main__ as cli
from examples.psyche.scenario import load_game, round_once, scripted


class RecordingPresenter:
    def __init__(self):
        self.frames = []

    def render(self, frame):
        self.frames.append(frame)
        return Rendering("Public saga of the hall.", (), "llm")


class PsychePresentationTests(unittest.TestCase):
    def test_autonomous_cli_invokes_presenter_each_turn(self):
        presenter = RecordingPresenter()
        session = PresentationSession(presenter, SimpleNamespace(show_symbolic=False))

        @contextmanager
        def configured(*args):
            yield session

        with patch.object(cli, "configured_session", configured), \
             patch("sys.argv", ["psyche", "--human", "none", "--presentation",
                                "llm", "--turns", "3", "--seed", "7"]), \
             redirect_stdout(io.StringIO()) as out:
            cli.main()

        self.assertEqual(len(presenter.frames), 3)
        self.assertEqual(out.getvalue().count("Public saga of the hall."), 3)
        for frame in presenter.frames:
            self.assertEqual((frame.component, frame.kind), ("hall", "round"))
            self.assertEqual(len(frame.state), 3)
            self.assertTrue(all(f.atom.startswith("last(") for f in frame.state))
            self.assertFalse(frame.derived or frame.options or frame.applied)
            self.assertTrue(all(f.atom.startswith("last(")
                                for f in frame.added + frame.removed))
        self.assertEqual(len(set(f.epoch for f in presenter.frames)), 3)

    def test_repeated_deeds_are_still_narrated(self):
        game = load_game()
        presenter = RecordingPresenter()
        session = PresentationSession(presenter, SimpleNamespace(show_symbolic=False))
        previous = cli.public_state(game)
        for turn in (1, 2):
            round_once(game, scripted(game, {p: [("wait", p)] for p in game.players}))
            previous = cli.display_turn(game, session, turn, previous, lambda _: None)
        first, second = presenter.frames
        self.assertEqual(first.state, second.state)
        self.assertFalse(second.added or second.removed)
        self.assertEqual(len(second.state), 3)

    def test_symbolic_turn_output_unchanged(self):
        game = load_game()
        previous = cli.public_state(game)
        round_once(game, scripted(game, {p: [("wait", p)] for p in game.players}))
        lines = []
        cli.display_turn(game, None, 1, previous, lines.append)
        self.assertEqual(lines, ["\nTurn 1", "aino: wait aino — done",
                                 "hero: wait hero — done", "mael: wait mael — done"])


if __name__ == "__main__":
    unittest.main()
