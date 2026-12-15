"""Optional engines: run with the two upstream checkouts on PYTHONPATH."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from petrell.mechanics import MechanicsError, Inconclusive, Session

ROOT = Path(__file__).resolve().parents[1]
HAS_PROTEUS = importlib.util.find_spec("proteus_bootstrap") is not None
HAS_ROSETTA = importlib.util.find_spec("rosetta_parser") is not None


@unittest.skipUnless(HAS_PROTEUS, "optional Proteus checkout")
class ProteusTests(unittest.TestCase):
    def setUp(self):
        from petrell.proteus import load
        self.engine = load(ROOT / "examples/proteus/nim/game.proteus")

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
        from petrell.proteus_migration import migrate
        src = (ROOT / "examples/proteus/nim/game.proteus").read_text()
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
        src = (ROOT / "examples/proteus/nim/game.proteus").read_text()
        with self.assertRaises(Inconclusive):
            Engine(src, limit=1).initialize()


@unittest.skipUnless(HAS_ROSETTA, "optional Rosetta checkout")
class RosettaTests(unittest.TestCase):
    def setUp(self):
        from petrell.rosetta import load
        self.engine = load(ROOT / "examples/rosetta/detective/game.json")

    def test_inference_drives_menu(self):
        s = Session.start(self.engine)
        for action, atom in [("search_registry", "Identity"),
                             ("read_case", "Motive"),
                             ("interview_witness", "Accusation")]:
            self.assertEqual(self.engine.decisions(s.state, "detective"), (action,))
            s.act("detective", action)
            obs = self.engine.observe(s.state, "detective")
            self.assertIn(atom, obs["reconstructible"])
            self.assertNotIn(atom, obs["acquired"])
        self.assertIsNone(self.engine.turn(s.state))

    def test_no_privileged_observation_or_illegal_acquisition(self):
        s = Session.start(self.engine)
        with self.assertRaises(MechanicsError):
            self.engine.observe(s.state, "other")
        with self.assertRaises(MechanicsError):
            s.act("detective", "read_case")
        self.assertEqual(s.state, self.engine.initial)
        s.act("detective", "search_registry")
        snap = json.loads(json.dumps(self.engine.snapshot(s.state)))
        self.assertEqual(self.engine.restore(snap), s.state)
        snap["state"] = []
        with self.assertRaises(MechanicsError):
            self.engine.restore(snap)


@unittest.skipUnless(HAS_ROSETTA, "optional Rosetta checkout")
class NetworkTests(unittest.TestCase):
    def setUp(self):
        from petrell.rosetta import load
        self.engine = load(ROOT / "examples/rosetta/information_exchange/game.json")

    def test_transfer_and_noninterference(self):
        from petrell.rosetta import NetworkState
        e = self.engine
        s = Session.start(e)
        self.assertEqual(e.residuals(s.state, "detective"), (frozenset({"Motive"}),))
        alternate = NetworkState((s.state.groups[0], e.diagram.squares), 0)
        self.assertEqual(e.observe(s.state, "detective"), e.observe(alternate, "detective"))
        self.assertEqual(e.decisions(s.state, "detective"), e.decisions(alternate, "detective"))
        s.act("detective", "send_fingerprint")
        self.assertIn("Motive", e.observe(s.state, "archivist")["reconstructible"])
        self.assertNotIn("Motive", e.observe(s.state, "detective")["reconstructible"])
        s.act("archivist", "send_motive")
        self.assertTrue(e.observe(s.state, "detective")["goal_established"])
        self.assertEqual(e.turn(s.state), "detective")
        self.assertEqual(e.residuals(s.state, "detective"), (frozenset(),))
        s.act("detective", "pass")
        s.act("archivist", "pass")
        self.assertIsNone(e.turn(s.state))
        self.assertEqual(e.restore(json.loads(json.dumps(e.snapshot(s.state)))), s.state)

    def test_local_planning_and_budget(self):
        from petrell.rosetta import NetworkEngine
        spec = {"actors": ["a"], "turns": 2, "initial": {"a": ["A"]},
                "goals": {"a": ["D"]}, "actions": [
                    {"id": "get_b", "actor": "a", "requires": ["A"], "grants": ["B"]},
                    {"id": "get_c", "actor": "a", "requires": ["B"], "grants": ["C"]}]}
        e = NetworkEngine("A, B, C ~ A, B, C, D", spec)
        state = e.initialize()
        self.assertEqual(e.plan(state, "a"), ("get_b", "get_c"))
        with self.assertRaises(Inconclusive):
            e.plan(state, "a", max_states=1)
        self.assertIsNone(self.engine.plan(self.engine.initialize(), "detective"))


if __name__ == "__main__":
    unittest.main()
