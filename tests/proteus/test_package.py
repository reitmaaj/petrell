import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from petrell.loader import Package
from petrell.mechanics import MechanicsError


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name) / "game"
        base.mkdir()
        for name in ("scenario", "game.mg", "translator", "controller"):
            (base / name).write_bytes(name.encode() + b"\r\n")
        self.manifest = base / "game.json"

    def package(self, **overrides):
        data = dict(scenario="scenario", grammars=["game.mg"], root="Game",
                    encoding="plain", translator="translator", controller="controller")
        self.manifest.write_text(json.dumps({**data, **overrides}), encoding="utf-8")
        return Package.open(self.manifest)

    def test_explicit_files_preserve_bytes(self):
        package = self.package()
        self.assertEqual(package.scenario, b"scenario\r\n")
        self.assertEqual(package.grammars, (b"game.mg\r\n",))
        self.assertEqual(package.translator, "translator\r\n")

    def test_original_constructor(self):
        package = self.package()
        self.assertEqual(Package(package.scenario, package.grammars, "Game", "plain",
                                 package.translator, package.controller), package)

    def test_reject_invalid_bindings(self):
        for change in (dict(grammars=[]), dict(root=None), dict(encoding="guess"),
                       dict(scenario="../sibling"), dict(controller="/outside"),
                       dict(rules=["no host dispatch"])):
            with self.subTest(change=change), self.assertRaises(MechanicsError):
                self.package(**change)
