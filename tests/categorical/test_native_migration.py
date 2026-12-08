"""The migration gate fails closed on different trajectories or workloads."""
import json
from pathlib import Path
import tempfile
import unittest

from examples.categorical.interregnum.experiments.compare import compare


class MigrationGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old = self.root / "old"
        self.new = self.root / "new"

    def write(self, root, *, key="miniature-1-test", events=True, audit=True,
              finished=True, digest="same", journal="same\n",
              specification="spec", cpu=2):
        folder = root / key
        folder.mkdir(parents=True, exist_ok=True)
        summary = {
            "metadata": {
                "format": 1, "case": {"size": "miniature"}, "case_id": key,
                "specification_sha256": specification, "initial_digest": "initial",
                "events": events, "audit": audit, "rounds": 10,
            },
            "simulation": {
                "seed": 7, "activations": 2, "finished": finished,
                "menus": 2, "admitted": 4, "commands": {"move": 2},
                "outcomes": {"ok": 2}, "final_digest": digest, "cpu_s": cpu,
            },
            "audited_activations": 2 if audit else 0,
        }
        (folder / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        if events:
            (folder / "events.jsonl").write_text(journal, encoding="utf-8")

    def test_matched_journals(self):
        self.write(self.old)
        self.write(self.new, cpu=1)
        report = compare(self.old, self.new)
        self.assertTrue(report["passed"])
        self.assertTrue(report["matched_cases"][0]["journal_checked"])
        self.assertEqual(report["matched_cases"][0]["cpu_ratio"], .5)

    def test_same_final_state_different_history(self):
        self.write(self.old)
        self.write(self.new, journal="different intermediate\n")
        report = compare(self.old, self.new)
        self.assertFalse(report["passed"])
        self.assertIn("event journal", report["failures"][0]["mismatches"])

    def test_mismatched_cases(self):
        self.write(self.old)
        self.write(self.new, key="another")
        self.assertFalse(compare(self.old, self.new)["passed"])

    def test_unfinished_and_different_specification(self):
        self.write(self.old)
        self.write(self.new, finished=False, specification="other")
        mismatch = compare(self.old, self.new)["failures"][0]["mismatches"]
        self.assertIn("unfinished run", mismatch)
        self.assertIn("metadata.specification_sha256", mismatch)

    def test_summary_only_requires_explicit_opt_in(self):
        self.write(self.old, events=False)
        self.write(self.new, events=False)
        self.assertFalse(compare(self.old, self.new)["passed"])
        report = compare(self.old, self.new, require_events=False)
        self.assertTrue(report["passed"])
        self.assertFalse(report["matched_cases"][0]["journal_checked"])

    def test_missing_journal_not_a_pass(self):
        self.write(self.old)
        self.write(self.new)
        (self.new / "miniature-1-test" / "events.jsonl").unlink()
        with self.assertRaises(FileNotFoundError):
            compare(self.old, self.new)

    def test_missing_summaries_and_empty_suites(self):
        self.old.mkdir()
        self.write(self.new)
        with self.assertRaises(ValueError):
            compare(self.old, self.new)
        (self.old / "incomplete").mkdir()
        with self.assertRaises(ValueError):
            compare(self.old, self.new)
