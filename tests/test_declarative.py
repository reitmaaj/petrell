import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from petrell.declarative import Engine, Store, ProtocolError, apply_transition


F = {"scope": ["x"], "detail": "local", "horizon": 10}
INITIAL = {"time": 0, "records": {"x": {"arbitrary": 1}}, "focus": F,
           "checkpoints": {"c": {"at": 5, "context": "external event"}}, "finished": False}
P = {"focus": F, "actor": "x", "prompt": "Choose", "options": ["try", "wait"], "selected": 0}
T = {"time": 5, "event": "event", "narration": "visible", "patch": {"x": {"arbitrary": 2}},
     "checkpoints": {"c": None}, "focus": {"scope": ["region"], "detail": "coarse", "horizon": 50},
     "finished": False}


class Script:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = []

    def __call__(self, operation, payload):
        self.calls.append((operation, payload))
        expected, answer = next(self.replies)
        if expected != operation:
            raise AssertionError((expected, operation))
        return deepcopy(answer)


class DeclarativeTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:", INITIAL, "rules")
        self.addCleanup(self.store.close)

    def test_choice_resolution_and_replay(self):
        model = Script([("propose", P), ("resolve", T)])
        engine = Engine(self.store, model, "rules", human="x")
        engine.step(lambda prompt, options: 1)
        self.assertEqual(model.calls[1][1]["selected"], 1)
        self.assertEqual(self.store.current()[1]["records"]["x"]["arbitrary"], 2)
        self.assertEqual(self.store.replay(), self.store.current()[1])
        self.assertEqual(len(self.store.history()[0]["trace"]), 2)

    def test_checkpoint_and_horizon(self):
        with self.assertRaises(ProtocolError):
            apply_transition(INITIAL, P, dict(T, time=6))
        with self.assertRaises(ProtocolError):
            apply_transition(INITIAL, dict(P, focus=dict(F, horizon=2)), T)
        self.assertEqual(INITIAL["records"]["x"]["arbitrary"], 1)

    def test_retry_does_not_repeat_player_choice(self):
        model = Script([("propose", P), ("resolve", dict(T, time=99)), ("resolve", T)])
        choices = []
        Engine(self.store, model, "rules", human="x").step(lambda *args: choices.append(args) or 0)
        self.assertEqual(len(choices), 1)
        self.assertIn("checkpoint", model.calls[-1][1]["correction"])

    def test_semantic_review(self):
        model = Script([("propose", P), ("resolve", T),
                        ("verify", {"valid": False, "issues": ["contradiction"]}),
                        ("resolve", T), ("verify", {"valid": True, "issues": []})])
        Engine(self.store, model, "rules", verify=True).step(lambda *args: self.fail())
        self.assertIn("contradiction", model.calls[3][1]["correction"])
        self.assertEqual(self.store.current()[0], 1)

    def test_failure_atomic(self):
        model = Script([("propose", P), ("resolve", dict(T, time=99))])
        with self.assertRaises(ProtocolError):
            Engine(self.store, model, "rules", attempts=1).step(lambda *args: 0)
        self.assertEqual(self.store.current(), (0, INITIAL))
        self.assertEqual(self.store.history(), [])

    def test_stale_commit(self):
        self.store.commit(0, INITIAL, P, 0, T, [])
        with self.assertRaises(ProtocolError):
            self.store.commit(0, INITIAL, P, 0, T, [])
        self.assertEqual(len(self.store.history()), 1)

    def test_resume_and_definition_binding(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "save.db"
            first = Store(path, INITIAL, "rules")
            first.commit(0, INITIAL, P, 0, T, [])
            first.close()
            second = Store(path, INITIAL, "rules")
            self.assertEqual(second.current()[0], 1)
            second.close()
            with self.assertRaises(ProtocolError):
                Store(path, INITIAL, "different")

    def test_materialization_is_record_creation(self):
        change = dict(T, patch={"new": {"unknown_schema": ["anything"]}})
        state = apply_transition(INITIAL, P, change)
        self.assertIn("new", state["records"])
        self.assertEqual(state["records"]["x"], INITIAL["records"]["x"])


if __name__ == "__main__":
    unittest.main()
