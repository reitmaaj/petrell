"""Load a new definition without registering code in the host."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from petrell.loader import Formalism, Language, Package, load, reader_service
from petrell.mechanics import MechanicsError
from petrell.proteus import Engine


class FormalismTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "library"
        self.folder = self.root / "echo"
        self.folder.mkdir(parents=True)
        self.definition = self.folder / "formalism.json"
        self.spec = dict(grammars=["Echo.mg"], root="Input", encoding="plain",
                         translator="translate", controller="controller", tree="leaf-text-v1")
        self.definition.write_text(json.dumps(self.spec))
        (self.folder / "Echo.mg").write_text(
            'module Echo; export Input; Input := "(" Word ")"; Word := [^()]+;')
        (self.folder / "translate").write_text(
            'artifact translate : T { entry(q) := ["ok", q] }')
        (self.folder / "controller").write_text(
            'artifact game : T { entry(q) := if fst(snd(q)) = "init" then fst(q) else [] }')
        self.game = base / "example" / "game.json"
        self.game.parent.mkdir()
        self.binding = dict(formalism="echo", scenario="input")
        self.game.write_text(json.dumps(self.binding))
        (self.game.parent / "input").write_bytes(b"(test)")

    def test_one_definition_many_sources(self):
        language = Language(Formalism.open(self.definition), reader_service())
        for word in ("test", "Åπ😀"):
            raw = ("(" + word + ")").encode()
            engine = Engine(language.prepare(raw))
            label, parts, spelling = engine.snapshot(engine.initialize())["state"]
            self.assertEqual((label, spelling), ("Input", []))
            self.assertEqual(parts, [["char", "("], ["child", [
                "Word", [["char", c] for c in word], word]], ["char", ")"]])
        first = load(self.game, formalism_root=self.root)
        self.assertNotEqual(first.identity, engine.identity)
        self.assertEqual(first.identity, Engine(language.prepare(b"(test)")).identity)
        saved = first.snapshot(first.initialize())
        for change in (dict(tree="parts-v1"), {}):
            # Even a descriptor-only change invalidates snapshots.
            self.definition.write_text(json.dumps({**self.spec, **change}) + "\n")
            other = load(self.game, formalism_root=self.root)
            with self.assertRaisesRegex(MechanicsError, "another engine"):
                other.restore(saved)

    def test_trust_roots_and_exact_fields(self):
        def reject():
            with self.assertRaises(MechanicsError):
                Package.open(self.game, formalism_root=self.root)
        for name in ("", ".", "..", "echo/.", "../echo", "/tmp", "a/b", None):
            self.game.write_text(json.dumps(dict(self.binding, formalism=name)))
            reject()
        for change in (dict(scenario="../library/echo/controller"), dict(controller="injected")):
            self.game.write_text(json.dumps({**self.binding, **change}))
            reject()
        self.game.write_text(json.dumps(self.binding))
        for change in (dict(tree="unknown"), dict(scenario="input"), dict(controller="../outside"),
                       dict(positions=None), dict(positions="unsupported")):
            self.definition.write_text(json.dumps({**self.spec, **change}))
            reject()
        self.definition.write_text(json.dumps(self.spec))
        (self.folder / "link").symlink_to(self.game)
        self.definition.write_text(json.dumps(dict(self.spec, translator="link")))
        reject()
        self.definition.unlink()
        self.definition.symlink_to(self.game)
        reject()
        (self.root / "alias").symlink_to(self.game.parent)
        self.game.write_text(json.dumps(dict(self.binding, formalism="alias")))
        reject()
