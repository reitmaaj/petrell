"""Verify what survives preparation, repeated loads and saved-session boundaries."""
from collections import Counter
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proteus_bootstrap import source

from graphs import fixture
from petrell import loader
from petrell.mechanics import Inconclusive, MechanicsError, Session


ROOT = Path(__file__).resolve().parents[2]


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = shutil.copytree(ROOT / "examples/proteus/nim", Path(tmp.name) / "game")
        self.formalisms = Path(tmp.name) / "formalisms"
        self.rules = shutil.copytree(ROOT / "formalisms/transitions", self.formalisms / "transitions")
        self.manifest = self.base / "game.json"

    def load(self, **options):
        return loader.load(self.manifest, formalism_root=self.formalisms, **options)

    def test_links_follow_grammars_and_moves_do_no_preparation(self):
        calls = Counter()
        run = loader.Reader._run

        def count(reader, operation, request):
            calls[operation] += 1
            return run(reader, operation, request)

        with patch.object(loader.Reader, "_run", count), patch.object(
                loader, "prepare_controller", wraps=loader.prepare_controller) as specialize:
            initial = self.load()
            calls.clear()  # The suite or a previous load may have primed the reader.
            warm = self.load()
            self.assertEqual(warm.identity, initial.identity)
            self.assertEqual(calls["self-grammar"], 0)
            self.assertEqual(calls["build"], 0)

            calls.clear()
            specialize.reset_mock()
            scenario = self.base / "game.rules"
            scenario.write_bytes(scenario.read_bytes().replace(b"[1, 2]", b"[1]"))
            changed = self.load()
            self.assertEqual(calls, {"read": 1})
            specialize.assert_called_once()
            self.assertEqual(changed.decisions(changed.initialize(), "white"), ("1",))

            calls.clear()
            grammar = self.rules / "Rules.mg"
            # A unique comment keeps this grammar cold even on a repeated in-process run.
            note = f"# {self.base.parent.name}\n".encode()
            grammar.write_bytes(note + grammar.read_bytes().replace(b'"initial "', b'"start "'))
            scenario.write_bytes(scenario.read_bytes().replace(b"initial ", b"start "))
            game = self.load()
            self.assertEqual(calls["build"], 1)
            self.assertEqual(calls["self-grammar"], 0)
            self.assertNotEqual(game.identity, changed.identity)
            with self.assertRaises(MechanicsError):
                game.restore(changed.snapshot(changed.initialize()))

            calls.clear()
            specialize.reset_mock()
            with patch.object(source, "parse", side_effect=AssertionError("parsed during play")):
                session = Session.start(game)
                for actor in ("white", "black", "white", "black", "white"):
                    session.act(actor, "1")
                self.assertIsNone(game.turn(session.state))
            self.assertFalse(calls)
            specialize.assert_not_called()

    def test_cache_keys_include_bootstrap_inputs_and_entry(self):
        reader = loader.reader_service()
        package = loader.Package.open(self.manifest, formalism_root=self.formalisms)
        machine = reader.build(package.grammars, package.root, package.encoding)
        inputs = loader._inputs()
        # Stop on cache misses before evaluating another full bootstrap.
        with patch.object(loader.Reader, "_run", side_effect=RuntimeError("cold")) as run:
            for index, value in enumerate(inputs):
                suffix = b" " if isinstance(value, bytes) else "x"
                changed = (*inputs[:index], value + suffix, *inputs[index + 1:])
                with self.subTest(index=index), patch.object(loader, "_inputs", return_value=changed):
                    with self.assertRaisesRegex(RuntimeError, "cold"):
                        loader.reader_service()
                    self.assertEqual(run.call_args.args[0], "self-grammar")
            for root, mode in (("Value", "plain"), (package.root, "canonical")):
                with self.assertRaisesRegex(RuntimeError, "cold"):
                    reader.build(package.grammars, root, mode)
                self.assertEqual(run.call_args.args[0], "build")
            self.assertIs(loader.reader_service(), reader)
            self.assertIs(reader.build(package.grammars, package.root, package.encoding), machine)

    def test_restore_all_states_in_a_fresh_engine(self):
        original = self.load()
        fresh = self.load()
        graph = fixture("nim")
        rows = {r["id"]: r for r in graph["states"]}
        pending = [graph["initial"]]
        states = {pending[0]: original.initialize()}
        for key in pending:
            state = states[key]
            restored = fresh.restore(json.loads(json.dumps(original.snapshot(state))))
            self.assertEqual(fresh.turn(restored), rows[key]["turn"])
            for actor in ("white", "black"):
                self.assertEqual(fresh.observe(restored, actor), original.observe(state, actor))
                self.assertEqual(fresh.decisions(restored, actor), original.decisions(state, actor))
            for edge in rows[key]["edges"]:
                move = edge["actor"], edge["move"]
                successor = original.advance(state, *move)
                self.assertEqual(fresh.advance(restored, *move), successor, (key, move))
                if edge["to"] not in states:
                    pending.append(edge["to"])
                    states[edge["to"]] = successor
        self.assertEqual(states.keys(), rows.keys())

    def test_incompatible_saves_fail_before_state_evaluation(self):
        def bound(version):
            return self.load(capabilities={"echo": (version, str)})

        original = self.load()
        session = Session.start(original)
        session.act("white", "1")
        before = original.snapshot(session.state)

        def reject(engine, save):
            with patch.object(engine, "turn", side_effect=AssertionError("stale state evaluated")):
                with self.assertRaises(MechanicsError):
                    session.state = engine.restore(save)
            self.assertEqual(before, original.snapshot(session.state))

        for protocol in (None, True, 1.0, "1", 999):
            reject(original, dict(before, protocol=protocol))
        reject(self.load(route="TM"), before)
        v1 = bound("v1")
        reject(bound("v2"), v1.snapshot(v1.initialize()))
        for name in ("formalism.json", "translate.proteus", "controller.proteus", "game.rules"):
            with self.subTest(name=name):
                path = (self.base if name == "game.rules" else self.rules) / name
                raw = path.read_bytes()
                changed = raw.replace(b"[1, 2]", b"[1, 3]") if name == "game.rules" else raw + b"\n"
                path.write_bytes(changed)
                reject(self.load(), before)
                path.write_bytes(raw)

    def test_warm_cache_cannot_bypass_limits(self):
        self.load()
        with self.assertRaises(Inconclusive):
            self.load(preparation_limit=1)
        limited = self.load(limit=1)
        with self.assertRaises(Inconclusive):
            limited.initialize()
