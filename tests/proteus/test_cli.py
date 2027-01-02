"""Exercise the two documented launch paths and the missing-dependency error."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from petrell.__main__ import main
from petrell.loader import load
from petrell.mechanics import play


ROOT = Path(__file__).resolve().parents[2]


class CliTests(unittest.TestCase):
    def race(self, *answers, status="finished", argv=()):
        screens, output = [], []

        def read(prompt):
            self.assertLess(len(screens), len(answers), "unexpected extra prompt")
            answer = answers[len(screens)]
            screens.append("\n".join(output + [prompt]))
            output.clear()
            if isinstance(answer, BaseException):
                raise answer
            return answer

        self.assertEqual(main(list(argv), read=read, write=output.append), 0)
        self.assertEqual(len(screens), len(answers))
        self.assertEqual(output[-1], status)
        self.assertNotRegex("\n".join(screens + output), r"(?i)\b(owner|tie)\b")
        return screens

    def test_simultaneous_claims_and_later_acknowledgments(self):
        screens = self.race("take", "1", "1", "1", argv=("--seed", "17"))
        outcomes = []
        for i, actor in enumerate(("alice", "bob")):
            offer, reply = screens[i], screens[i + 2]
            for word in (actor, "treasure", "take", "decline"):
                self.assertIn(word, offer)
            self.assertNotRegex(offer, r"won|lost|ack_")
            self.assertIn(actor, reply)
            if "won" in reply:
                self.assertIn("ack_win", reply)
                self.assertNotRegex(reply, r"lost|ack_loss")
                outcomes.append("won")
            else:
                self.assertIn("lost", reply)
                self.assertIn("ack_loss", reply)
                self.assertNotIn("ack_win", reply)
                outcomes.append("lost")
        self.assertCountEqual(outcomes, ["won", "lost"])

    def test_defer_preserves_the_offer_and_decline_finishes(self):
        screens = self.race("0", "0", "decline", "2")
        for actor, screen in zip(("alice", "bob") * 2, screens):
            self.assertIn(actor, screen)
            self.assertIn("treasure", screen)
            self.assertIn("decline", screen)

    def test_invalid_input_reprompts_before_submission(self):
        screens = self.race("99", "ack_win", "2", "2")
        self.assertIn("alice", screens[0])
        self.assertIn("bob", screens[-1])

    def test_cancel_after_one_private_selection(self):
        for stop in ("q", "quit", EOFError(), KeyboardInterrupt()):
            with self.subTest(stop=stop):
                screens = self.race("take", stop, status="cancelled")
                self.assertIn("bob", screens[1])
                self.assertNotRegex(screens[1], r"won|lost|ack_")

    def test_scripted_nim(self):
        manifest = ROOT / "examples/proteus/nim/game.json"
        with redirect_stdout(StringIO()) as out:
            result = play(load, [str(manifest), "--moves", "2", "2", "1"])
        self.assertEqual(result, 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[-1], "finished")
        actor, view = lines[-2].split(" ", 1)
        self.assertEqual(actor, "white")
        self.assertEqual(json.loads(view), ["black", [], "white"])

    def test_missing_proteus_reports_setup_instructions(self):
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        for args in (["petrell"], ["petrell.loader", "examples/proteus/nim/game.json"]):
            with self.subTest(module=args[0]):
                run = subprocess.run([sys.executable, "-S", "-m", *args], cwd=ROOT,
                                     env=env, input="", capture_output=True,
                                     text=True, timeout=30)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("Proteus", run.stderr)
                self.assertIn("PYTHONPATH", run.stderr)
                self.assertNotIn("Traceback", run.stderr)
