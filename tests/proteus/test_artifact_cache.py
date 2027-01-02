"""Disk cache provenance, invalidation and recovery through the real loader."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proteus_bootstrap import core
from proteus_bootstrap.modular_parsing import dsl, storage

from petrell import loader
from petrell.admitted_cache import ArtifactCache, ENVIRONMENT, cache_directory
from petrell.mechanics import Inconclusive, MechanicsError, Session


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "examples/proteus/nim/game.json"


class CacheDirectoryTests(unittest.TestCase):
    def select(self, platform="linux", **env):
        with patch.object(sys, "platform", platform), patch.dict(os.environ, env, clear=True):
            return cache_directory()

    def test_xdg_or_home(self):
        home, xdg = ROOT / "home", ROOT / "cache"
        self.assertEqual(self.select(XDG_CACHE_HOME=str(xdg)), xdg / "petrell")
        self.assertEqual(self.select(HOME=str(home), XDG_CACHE_HOME=str(xdg)), xdg / "petrell")
        for env in ({}, {"XDG_CACHE_HOME": ""}, {"XDG_CACHE_HOME": "relative"}):
            with self.subTest(env=env):
                self.assertEqual(self.select(HOME=str(home), **env), home / ".cache/petrell")
                self.assertIsNone(self.select(**env))
        self.assertIsNone(self.select(HOME="relative"))

    def test_override_and_opt_out(self):
        env = {"HOME": str(ROOT), "XDG_CACHE_HOME": str(ROOT / "cache")}
        self.assertIsNone(self.select("darwin", **env))
        for value, expected in (("relative", Path.cwd() / "relative"), (str(ROOT), ROOT),
                                ("", None)):
            with self.subTest(value=value):
                env[ENVIRONMENT] = value
                self.assertEqual(self.select(**env), expected)
                self.assertIsNone(self.select("darwin", **env))


def load_tests(loader, tests, pattern):
    if sys.platform.startswith("linux"):
        return tests
    return loader.loadTestsFromTestCase(CacheDirectoryTests)


class PersistentReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.cache = Path(directory.name) / "xdg" / "petrell"
        cls.keys = []
        original = ArtifactCache.read

        def record(cache, key, root):
            cls.keys.append(key)
            return original(cache, key, root)

        with patch.dict(os.environ, XDG_CACHE_HOME=str(cls.cache.parent)), patch.object(
                ArtifactCache, "read", record):
            os.environ.pop(ENVIRONMENT, None)
            cls.game = loader.load(MANIFEST)
        if len(cls.keys) != 2 or not all((cls.cache / key).is_file() for key in cls.keys):
            raise AssertionError("cold load did not publish both admitted machines")

    def test_fresh_process_reuses_both_machines_and_checks_scenario(self):
        script = """
import json
from unittest.mock import patch
from petrell import loader
from petrell.mechanics import Session
original = loader.Reader._run
calls = []
def checked(self, operation, request):
    calls.append(operation)
    if operation != 'read':
        raise AssertionError(operation)
    return original(self, operation, request)
with patch.object(loader.Reader, '_run', checked):
    game = loader.load('examples/proteus/nim/game.json')
session = Session.start(game)
for actor, move in [('white', '2'), ('black', '2'), ('white', '1')]:
    session.act(actor, move)
print(json.dumps([game.identity, calls, game.observe(session.state, 'white'),
                  loader.core.run.__code__.co_filename]))
"""
        env = dict(os.environ, XDG_CACHE_HOME=str(self.cache.parent))
        env.pop(ENVIRONMENT, None)
        proteus = Path(core.__file__).resolve().parents[1]
        # An alternative spelling of the same checkout must retain cache identity.
        filename = core.run.__code__.co_filename
        env["PYTHONPATH"] = (os.path.relpath(proteus, ROOT)
                             if Path(filename).resolve() == Path(filename) else str(proteus))
        result = subprocess.run([sys.executable, "-S", "-c", script], cwd=ROOT, env=env,
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        session = Session.start(self.game)
        for actor, move in (("white", "2"), ("black", "2"), ("white", "1")):
            session.act(actor, move)
        expected = [self.game.identity, ["read"], self.game.observe(session.state, "white")]
        *observed, imported_filename = json.loads(result.stdout)
        self.assertNotEqual(imported_filename, filename)
        self.assertEqual(observed, json.loads(json.dumps(expected)))

    def test_dependency_inputs_and_link_parameters_cause_misses(self):
        package = loader.Package.open(MANIFEST)
        inputs = loader._inputs()
        # A fresh Reader exercises persistent lookup instead of a process-local hit.
        with patch.object(loader.Reader, "_run", side_effect=RuntimeError("miss")) as run:
            for index, value in enumerate(inputs):
                suffix = b" " if isinstance(value, bytes) else "x"
                changed = (*inputs[:index], value + suffix, *inputs[index + 1:])
                with self.subTest(input=index), self.assertRaisesRegex(RuntimeError, "miss"):
                    loader.Reader(_assets=changed, _directory=self.cache)
                self.assertEqual(run.call_args.args[0], "self-grammar")

            with patch.object(loader.system, "program", return_value=core.L("changed")):
                with self.assertRaisesRegex(RuntimeError, "miss"):
                    loader.Reader(_assets=inputs, _directory=self.cache)
                self.assertEqual(run.call_args.args[0], "self-grammar")

            reader = loader.Reader(_assets=inputs, _directory=self.cache)
            original = package.grammars, package.root, package.encoding
            reader.build(*original)
            for args in (((package.grammars[0] + b"\n", *package.grammars[1:]), *original[1:]),
                         (package.grammars, "Value", package.encoding),
                         (package.grammars, package.root, "canonical")):
                with self.subTest(args=args[1:]), self.assertRaisesRegex(RuntimeError, "miss"):
                    reader.build(*args)
                self.assertEqual(run.call_args.args[0], "build")
        self.assertEqual(len(list(self.cache.iterdir())), 2)

    def test_reordering_modules_misses_the_disk_cache(self):
        modules = (b'module Start; export Start, Slot; Start := Slot; Slot;',
                   b'module Other; import Slot from Start; Slot |= "x";')
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            # Copy the admitted self-reader so the first link starts cold.
            shutil.copyfile(self.cache / self.keys[0], cache / self.keys[0])
            (cache / self.keys[0]).chmod(0o600)
            loader.Reader(_directory=cache).build(modules, "Start")
            fresh = loader.Reader(_directory=cache)
            with patch.object(fresh, "_run", side_effect=RuntimeError("miss")) as run:
                fresh.build(modules, "Start")
                with self.assertRaisesRegex(RuntimeError, "miss"):
                    fresh.build(modules[::-1], "Start")
                self.assertEqual(run.call_args.args[0], "build")

    def test_lower_budget_cannot_borrow_a_cached_admission(self):
        with self.assertRaises(Inconclusive):
            loader.Reader(limit=1, _directory=self.cache)
        reader = loader.Reader(_directory=self.cache)
        reader.limit = 1
        package = loader.Package.open(MANIFEST)
        with self.assertRaises(Inconclusive):
            reader.build(package.grammars, package.root, package.encoding)

    def test_invalid_scenario_still_rejected_on_disk_hit(self):
        package = loader.Package.open(MANIFEST)
        language = loader.Language(package, loader.Reader(_directory=self.cache))
        with self.assertRaises(MechanicsError) as err:
            language.prepare(package.scenario + b"\xff")
        self.assertNotIsInstance(err.exception, Inconclusive)

    def test_corrupt_link_rebuilds_and_rejected_link_is_not_stored(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            bootstrap, linked = self.keys
            shutil.copyfile(self.cache / bootstrap, cache / bootstrap)
            (cache / bootstrap).chmod(0o600)
            damaged = cache / linked
            damaged.write_bytes(b"partial record")
            damaged.chmod(0o600)
            reader = loader.Reader(_directory=cache)
            package = loader.Package.open(MANIFEST)
            machine = reader.build(package.grammars, package.root, package.encoding)
            self.assertTrue(core.tree_equal(ArtifactCache(cache).read(linked, package.root), machine))
            with self.assertRaises(MechanicsError) as err:
                reader.build([b'module Broken; export X; X := "a";'], "Missing")
            self.assertNotIsInstance(err.exception, Inconclusive)
            self.assertCountEqual([path.name for path in cache.iterdir()], self.keys)


class ArtifactStorageTests(unittest.TestCase):
    machine = core.L("mg/1", dsl.word("Root"), "rules", "dispatch", None)

    def test_private_creation_preserves_existing_parent_permissions(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            base.chmod(0o750)
            leaf = base / "new" / "xdg" / "petrell"
            cache = ArtifactCache(leaf)
            cache.write("0" * 64, self.machine)
            self.assertIsNotNone(cache.read("0" * 64, "Root"))
            self.assertEqual(base.stat().st_mode & 0o777, 0o750)
            for path in (base / "new", leaf.parent, leaf):
                self.assertEqual(path.stat().st_mode & 0o777, 0o700)

    def test_blocked_parent_and_symlink_leaf_disable_storage(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            blocked, link = base / "file", base / "link"
            blocked.write_text("unchanged")
            link.symlink_to(base, target_is_directory=True)
            for path in (blocked / "petrell", link):
                cache = ArtifactCache(path)
                cache.write("0" * 64, self.machine)
                self.assertIsNone(cache.read("0" * 64, "Root"))
            self.assertEqual(blocked.read_text(), "unchanged")
            self.assertCountEqual(base.iterdir(), [blocked, link])

    def test_rejects_bad_envelopes_keys_graphs_roots_and_permissions(self):
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            cache = ArtifactCache(directory)
            key, other = "0" * 64, "1" * 64
            cache.write(key, self.machine)
            path = directory / key
            record = path.read_bytes()
            self.assertTrue(core.tree_equal(cache.read(key, "Root"), self.machine))
            self.assertIsNone(cache.read(key, "Other"))
            (directory / other).write_bytes(record)
            (directory / other).chmod(0o600)
            self.assertIsNone(cache.read(other, "Root"))
            bad_graph = b'["proteus-dag/1", [[0, 0]]]'
            wrong_machine = storage.dumps(core.L("mg/2")).encode("ascii")
            for payload in (bad_graph, wrong_machine):
                with self.subTest(payload=payload):
                    path.write_bytes(key.encode() + b"\n" + sha256(payload).hexdigest().encode()
                                     + b"\n" + payload)
                    self.assertIsNone(cache.read(key, "Root"))
            path.write_bytes(record[:-2])
            self.assertIsNone(cache.read(key, "Root"))
            path.write_bytes(record)
            path.chmod(0o640)
            self.assertIsNone(cache.read(key, "Root"))
            directory.chmod(0o750)
            cache.write(other, self.machine)
            self.assertEqual((directory / other).read_bytes(), record)
            directory.chmod(0o700)
            path.unlink()
            path.symlink_to(directory / other)
            self.assertIsNone(cache.read(key, "Root"))

    def test_concurrent_publication_leaves_a_complete_entry(self):
        with TemporaryDirectory() as directory:
            cache = ArtifactCache(Path(directory) / "new")
            key = "0" * 64
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(list(pool.map(lambda _: cache.write(key, self.machine), range(12))),
                                 [None] * 12)
            self.assertTrue(core.tree_equal(cache.read(key, "Root"), self.machine))
            self.assertEqual([path.name for path in cache.directory.iterdir()], [key])
