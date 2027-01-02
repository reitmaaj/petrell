"""Native controller tests extracted from the experimental engine branch."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from petrell.mechanics import Inconclusive, MechanicsError, Session

NIM = Path(__file__).resolve().parents[1] / "fixtures/native-nim"


class ProteusTests(unittest.TestCase):
    def setUp(self):
        from petrell.proteus import load
        self.engine = load(NIM / "game.proteus")

    def test_native_complete_game(self):
        s = Session.start(self.engine)
        for actor, choice, count in [
                ("white", "2", 3), ("black", "2", 1), ("white", "1", 0)]:
            self.assertEqual(self.engine.turn(s.state), actor)
            self.assertEqual(self.engine.decisions(s.state, actor),
                             ("1", "2") if count != 0 else ("1",))
            s.act(actor, choice)
            self.assertEqual(len(self.engine.observe(s.state, actor)[1]), count)
        self.assertIsNone(self.engine.turn(s.state))
        self.assertEqual(self.engine.observe(s.state, "white")[2], "white")

    def test_rejection_and_snapshot(self):
        s = Session.start(self.engine)
        before = s.state
        for actor, move in [("black", "1"), ("white", "3")]:
            with self.assertRaises(MechanicsError):
                s.act(actor, move)
            self.assertEqual(s.state, before)
        s.act("white", "2")
        snap = json.loads(json.dumps(self.engine.snapshot(s.state)))
        self.assertEqual(self.engine.restore(snap), s.state)
        snap["engine"] = "other"
        with self.assertRaises(MechanicsError):
            self.engine.restore(snap)

    def test_checked_native_paths(self):
        from petrell.proteus import Engine
        from proteus_bootstrap import core
        from handover import migrate
        src = (NIM / "game.proteus").read_text()
        baseline = Session.start(self.engine)
        trace = []
        for actor, move in [("white", "2"), ("black", "2"), ("white", "1")]:
            trace.append((self.engine.observe(baseline.state, actor),
                          self.engine.decisions(baseline.state, actor)))
            baseline.act(actor, move)
        for route, language in [("TM", "M"), ("TL", "Lambda")]:
            engine = Engine(src, route=route, limit=8000000)
            self.assertEqual(engine.language, language)
            # Live migration checks all remaining continuations before commit.
            live = Session.start(self.engine)
            live.act("white", "2")
            prior = live.state
            with self.assertRaises(Inconclusive):
                migrate(live, engine, ("white", "black"), max_states=1)
            self.assertIs(live.engine, self.engine)
            self.assertEqual(live.state, prior)
            record = migrate(live, engine, ("white", "black"))
            self.assertGreater(record.states, 1)
            self.assertIs(live.engine, engine)
            with patch.object(core, "run", side_effect=AssertionError("T used")):
                session = Session.start(engine)
                for i, (actor, move) in enumerate(
                        [("white", "2"), ("black", "2"), ("white", "1")]):
                    self.assertEqual((engine.observe(session.state, actor),
                                      engine.decisions(session.state, actor)), trace[i])
                    session.act(actor, move)
                self.assertIsNone(engine.turn(session.state))
                self.assertEqual(engine.observe(session.state, "white")[2], "white")
                live.act("black", "2")
                live.act("white", "1")
                self.assertEqual(engine.observe(live.state, "white")[2], "white")

    def test_direct_native_lambda(self):
        from petrell.proteus import Engine
        src = """
        artifact game : Lambda {
          entry(q) :=
            if fst(q) = "init" then "initial"
            else if fst(q) = "turn" then
              if fst(snd(q)) = "initial" then "alice" else []
            else if fst(q) = "observe" then fst(snd(q))
            else if fst(q) = "decisions" then ["finish"]
            else if fst(q) = "advance" then ["ok", "finished"]
            else ["reject"]
        }
        """
        engine = Engine(src, limit=8000000)
        session = Session.start(engine)
        self.assertEqual(engine.language, "Lambda")
        session.act("alice", "finish")
        self.assertIsNone(engine.turn(session.state))
        self.assertEqual(engine.observe(session.state, "alice"), "finished")

    def test_capability_continuation_and_atomic_failure(self):
        from petrell.proteus import Engine
        src = """
        artifact game : T {
          entry(q) :=
            if fst(q) = "init" then "initial"
            else if fst(q) = "turn" then
              if fst(snd(q)) = "initial" then "alice" else []
            else if fst(q) = "observe" then fst(snd(q))
            else if fst(q) = "decisions" then ["solve"]
            else if fst(q) = "advance" then ["call", "echo", "input", "continuation"]
            else if fst(q) = "resume" then
              if fst(snd(q)) = "continuation" then
                ["ok", fst(snd(snd(q)))] else ["reject"]
            else ["reject"]
        }
        """
        calls = []
        def echo(value):
            calls.append(value)
            return "answer"
        engine = Engine(src, capabilities={"echo": ("v1", echo)})
        session = Session.start(engine)
        session.act("alice", "solve")
        self.assertEqual(calls, ["input"])
        self.assertEqual(engine.observe(session.state, "alice"), "answer")
        for kwargs, error in [
                ({}, MechanicsError),
                ({"capabilities": {"echo": ("v1", lambda _: None)}}, Inconclusive),
                ({"capabilities": {"echo": ("v1", echo)}, "max_calls": 0}, Inconclusive)]:
            session = Session.start(Engine(src, **kwargs))
            with self.assertRaises(error):
                session.act("alice", "solve")
            self.assertEqual(session.state, "initial")

    def test_budget_not_rejection(self):
        from petrell.proteus import Engine
        src = (NIM / "game.proteus").read_text()
        with self.assertRaises(Inconclusive):
            Engine(src, limit=1).initialize()

    def test_graph(self):
        from graphs import assert_nim
        from petrell.proteus import load
        for filename in ("game.proteus", "m.json", "lambda.json"):
            with self.subTest(filename=filename):
                assert_nim(self, load(NIM / filename))

    def test_bad_reply_and_exhaustion_leave_state_unchanged(self):
        session = Session.start(self.engine)
        old = session.state
        original = self.engine.execute
        for bad, kind in [(self.engine.core.L("ok"), MechanicsError),
                          (self.engine.core.L("reject"), MechanicsError),
                          (self.engine.core.L("call", "missing", "x", "k"), MechanicsError),
                          (None, Inconclusive)]:
            def execute(request):
                if request[0] != "advance":
                    return original(request)
                if bad is None:
                    raise self.engine.core.Limit("advance")
                return bad
            with patch.object(self.engine, "execute", execute):
                with self.assertRaises(kind) as error:
                    session.act("white", "1")
                self.assertIs(type(error.exception), kind)
                self.assertIs(session.state, old)
