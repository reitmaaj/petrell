"""Regression tests for the Psyche CLI's scene-based presentation."""
import io
import json
import unittest
from contextlib import contextmanager, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from petrell import Atom
from petrell.presentation.frame import Frame, Rendering
from petrell.presentation.session import PresentationSession
from petrell.presentation.http import HTTPModel, SAGA_SYSTEM
from petrell.presentation.config import LLMConfig
from examples.psyche import __main__ as cli
from examples.psyche.saga import Saga, deed_text
from examples.psyche.scenario import load_game, round_once, scripted


class RecordingPresenter:
    def __init__(self):
        self.frames = []

    def render(self, frame):
        self.frames.append(frame)
        return Rendering("Public saga of the hall.", (), "llm")


def play(*args):
    presenter = RecordingPresenter()
    session = PresentationSession(presenter, SimpleNamespace(show_symbolic=False))

    @contextmanager
    def configured(*args):
        yield session

    with patch.object(cli, "configured_session", configured), \
         patch("sys.argv", ["psyche", "--human", "none", "--presentation",
                            "llm", "--seed", "7", *args]), \
         redirect_stdout(io.StringIO()) as out:
        cli.main()
    return presenter.frames, out.getvalue()


class PsychePresentationTests(unittest.TestCase):
    def test_autonomous_cli_groups_turns_and_flushes_final_scene(self):
        frames, output = play("--turns", "7")
        self.assertEqual(len(frames), 2)
        self.assertEqual(output.count("Public saga of the hall."), 2)
        for frame in frames:
            self.assertEqual((frame.component, frame.kind), ("hall_minds", "saga"))
            self.assertFalse(frame.derived or frame.options or frame.applied)
            self.assertFalse(frame.added or frame.removed)
            self.assertTrue(any(f.atom.startswith("choice_in_scene(") for f in frame.state))
        self.assertIn("scene_span(1, 5)", [f.atom for f in frames[0].state])
        self.assertIn("scene_span(6, 7)", [f.atom for f in frames[1].state])

    def test_public_and_restricted_viewpoints(self):
        for viewpoint, component in (("none", "hall"), ("aino", "hall_minds")):
            frames, _ = play("--turns", "2", "--scene-turns", "1", "--minds", viewpoint)
            self.assertEqual(len(frames), 2)
            for frame in frames:
                self.assertEqual(frame.component, component)
                private = [f.atom for f in frame.state if f.atom.startswith(
                    ("felt(", "intended(", "choice_in_scene("))]
                if viewpoint == "none":
                    self.assertFalse(private)
                else:
                    self.assertTrue(all(', "aino",' in a for a in private))

    def test_routine_actions_have_no_individual_deed_or_success_record(self):
        saga = Saga(2)
        for turn in (1, 2):
            saga.append(turn, (("hero", "eat", "hero", "done"),
                               ("aino", "rest", "aino", "done"),
                               ("mael", "wait", "mael", "done")))
        frame = saga.frame(2)
        atoms = [f.atom for f in frame.state]
        self.assertEqual(len(atoms), 2)
        self.assertTrue(any(a.startswith("ordinary_interval(6,") for a in atoms))
        self.assertFalse(any("done" in a or a.startswith("last(") for a in atoms))
        self.assertFalse(frame.added or frame.removed)
        self.assertIsNone(saga.frame(3))

    def test_repeated_pivotal_deeds_and_continuity_are_distinct(self):
        saga = Saga(2)
        deed = (("hero", "duel", "mael", "victory"),)
        saga.append(1, deed)
        saga.append(2, deed)
        first = saga.frame(2)
        saga.append(3, (("mael", "raid", "hero", "burned"),))
        second = saga.frame(3)
        atoms = [f.atom for f in first.state]
        self.assertTrue(any(a.startswith("deed(1,") for a in atoms))
        self.assertTrue(any(a.startswith("deed(2,") for a in atoms))
        atoms = [f.atom for f in second.state]
        self.assertEqual(sum(a.startswith("earlier_deed(") for a in atoms), 2)
        self.assertEqual(sum(a.startswith("deed(") for a in atoms), 1)
        self.assertTrue(any("irreplaceable heirloom" in a for a in atoms))

    def test_private_projection_does_not_leak_other_minds(self):
        saga = Saga(1, ("hero",))
        trace = (
            Atom("decision", ("hero", 1, "scheme", "mael")),
            Atom("reason", ("hero", 1, "support", "ambition", 5)),
            Atom("mental_change", ("hero", 1, "goal", "crown", "mael", "dormant", "active")),
            Atom("decision", ("mael", 1, "brood", "hero")),
        )
        saga.append(1, (("hero", "prepare", "hero", "done"),), trace)
        facts = [f.atom for f in saga.frame(1).state]
        self.assertTrue(any("resolves to take the crown" in a and "ambition" in a
                            and "dormant to active" in a for a in facts))
        self.assertFalse(any("nurses wrath" in a for a in facts))

    def test_deed_meaning_never_claims_unobserved_events(self):
        self.assertIn("crown passed", deed_text("hero", "claim", "mael", "victory"))
        self.assertIn("failed", deed_text("hero", "claim", "mael", "defeat"))
        self.assertIn("no longer held", deed_text("hero", "claim", "mael", "stale"))
        self.assertNotIn("died", deed_text("mael", "raid", "aino", "burned"))
        self.assertIsNone(deed_text("aino", "eat", "aino", "done"))

    def test_wire_payload_uses_saga_specific_editorial_instructions(self):
        frames, _ = play("--turns", "5")
        model = object.__new__(HTTPModel)
        model.config = LLMConfig(model="mock-model")
        body = json.loads(model.encode(frames[0].payload()))
        system = body["messages"][0]["content"]
        self.assertIn(SAGA_SYSTEM, system)
        self.assertIn("Omit meals", system)
        self.assertIn("not a simulation report", system)
        payload = json.loads(body["messages"][1]["content"])
        self.assertEqual(payload["kind"], "saga")
        self.assertFalse(payload["removed"] or payload["added"])
        self.assertLess(len(model.encode(frames[0].payload())), model.config.max_request_bytes)
        ordinary = json.loads(model.encode(Frame("hero", 1, "decision").payload()))
        self.assertNotIn(SAGA_SYSTEM, ordinary["messages"][0]["content"])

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
