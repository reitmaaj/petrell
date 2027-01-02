from pathlib import Path
import unittest

from proteus_bootstrap import core, internal, native_utf8, relations, source
from proteus_bootstrap.modular_parsing import storage, system


class DependencyTests(unittest.TestCase):
    def test_runtime_and_reader_assets(self):
        base = Path(core.__file__).resolve().parents[1] / "examples/modular_parsing"
        seed = storage.loads((base / "stage0.json").read_bytes())
        self.assertEqual(next(core.items(seed)), "mg/1")
        self.assertIn(b"module ", (base / "reference/grammar.mg").read_bytes())
        self.assertTrue(system.program())
        program = source.parse('artifact echo : T {entry(x) := x}')[0].native
        self.assertEqual(relations.execute(program, "ready"), "ready")
        self.assertTrue(internal.S)
        self.assertTrue(native_utf8.decoder_table())
