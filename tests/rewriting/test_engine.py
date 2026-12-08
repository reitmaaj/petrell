"""Native integration tests; run in a fresh process for each scenario."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

from petrell.rewriting import Scenario

ROOT = Path(__file__).resolve().parents[2]
TREASURE = ROOT / "examples/rewriting/treasure/game.json"
ECONOMY = ROOT / "examples/rewriting/economy/game.json"


class ManifestTests(unittest.TestCase):
    def test_digest(self):
        a = Scenario.load(TREASURE)
        b = Scenario.load(TREASURE)
        self.assertEqual(a.digest, b.digest)
        self.assertNotEqual(a.digest, Scenario.load(ECONOMY).digest)
        self.assertEqual(len(a.sources), 1)


@unittest.skipUnless(importlib.util.find_spec("maude"), "optional Maude missing")
class NativeTests(unittest.TestCase):
    def run_code(self, code, scenario=TREASURE):
        prefix = (
            "from petrell.rewriting import Engine, Scenario, RewriteError\n"
            f"s = Scenario.load({str(scenario)!r})\n"
            "e = Engine(s, seed=7)\n"
        )
        result = subprocess.run([sys.executable, "-c", prefix + code],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_private_menus_and_competition(self):
        self.run_code("""
assert str(e.actor()) == 'alice'
assert [str(x) for x in e.intentions()] == ['take', 'pass']
e.step(0)
assert str(e.actor()) == 'bob'
assert str(e.observation()) == 'treasureAvailable'
assert len(e.outcomes(0)[1]) == 2
other = Engine(s)
other.step(1)
assert e.observation().equal(other.observation())
assert [str(x) for x in e.intentions()] == [str(x) for x in other.intentions()]
e.step(0)
assert e.finished()
assert str(e.state) in ('won(alice)', 'won(bob)')
""")

    def test_replay_and_tamper(self):
        self.run_code("""
a = e.step(0)
b = e.step(0)
f = Engine(s)
f.replay(a)
bad = dict(b, post='unclaimed')
try:
    f.replay(bad)
except RewriteError:
    pass
else:
    raise AssertionError('tampered journal accepted')
assert f.sequence == 1
f.replay(b)
assert f.state.equal(e.state)
""")

    def test_invalid_selection_atomic(self):
        self.run_code("""
before = e.state.copy()
for i in (-1, 2, True):
    try:
        e.step(i)
    except RewriteError:
        pass
    else:
        raise AssertionError('invalid selection accepted')
assert e.state.equal(before)
assert e.sequence == 0
""")

    def test_verification(self):
        self.run_code("""
assert e.explore('exclusive')['status'] == 'exhausted'
assert e.explore('exclusive', depth=0)['status'] == 'bounded'
assert e.explore('exclusive', states=1)['status'] == 'bounded'
assert e.explore('nobodyWins')['status'] == 'counterexample'
assert str(e.state) == 'initial'
assert e.sequence == 0
""")

    def test_ac_resource_conservation(self):
        self.run_code("""
assert e.explore('conserved')['status'] == 'exhausted'
e.step(0)
e.step(0)
assert [str(x) for x in e.intentions()] == ['pass']
e.step(0)
assert e.finished()
assert str(e.call('conserved', 'Bool', e.state)) == 'true'
""", ECONOMY)

    def test_cli_and_journal(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "game.jsonl"
            cmd = [sys.executable, "-m", "petrell.rewriting", str(TREASURE)]
            result = subprocess.run(cmd + ["--human", "none", "--journal", str(journal)],
                                    cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            records = [json.loads(line) for line in journal.read_text().splitlines()]
            self.assertEqual(len(records), 2)
            result = subprocess.run(cmd + ["--replay", str(journal)], cwd=ROOT,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Replayed 2", result.stdout)


if __name__ == "__main__":
    unittest.main()
