"""Check the modular reader independently of any game's rule vocabulary."""
import unittest
from unittest.mock import patch

from proteus_bootstrap import core, native_utf8, source
from proteus_bootstrap.modular_parsing import dsl

from petrell.loader import Reader, text_tree
from reader_fixture import reader_service
from petrell.mechanics import Inconclusive, MechanicsError


BASE = b'module Base; export Root, Slot; Root := "(" Slot ")"; Slot := "x";'
EXTRA = b'module Extra; import Slot from Base; Slot |= Pair; Pair := "!" . .;'
RAW = "(!π😀)".encode("utf-8")


def encoded_tree(tree):
    """Test inverse, using only the two structural tags."""
    name, parts = core.items(tree)
    encoded = []
    for part in core.items(parts):
        tag, value = core.items(part)
        if tag == "child":
            payload = encoded_tree(value)
        elif tag == "char":
            payload = dsl.bits(ord(value))
        else:
            raise AssertionError(tag)
        encoded.append(core.L(tag, payload))
    return core.L(dsl.word(name), core.L(*encoded))


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = reader_service()
        cls.machine = cls.reader.build([BASE, EXTRA], root="Root")

    def test_module_order_and_text_round_trip(self):
        other = self.reader.build([EXTRA, BASE], root="Root")
        for raw in (RAW, b"(x)"):
            checked = self.reader.read(self.machine, raw)
            self.assertTrue(core.tree_equal(checked, self.reader.read(other, raw)))
            text = text_tree(checked)
            self.assertEqual(text[0], "Root")
            self.assertTrue(core.tree_equal(checked, encoded_tree(text)))

    def test_bad_links(self):
        for extension in (b'module Bad; import Unknown from Base;',
                          b'module Bad; import Slot from Base; Slot |= "x";'):
            with self.subTest(extension=extension), self.assertRaises(MechanicsError) as err:
                self.reader.build([BASE, extension], root="Root")
            self.assertNotIsInstance(err.exception, Inconclusive)

    def test_strict_bytes_and_full_consumption(self):
        with patch.object(source, "parse", side_effect=AssertionError("parser fallback")):
            for raw in (b"(!a\xff)", RAW + b"\n"):
                with self.subTest(raw=raw), self.assertRaises(MechanicsError) as err:
                    self.reader.read(self.machine, raw)
                self.assertNotIsInstance(err.exception, Inconclusive)

    def test_replay_rejects_modified_event(self):
        data = native_utf8.transport(RAW)
        events = self.reader.request("parse", self.machine, data)
        replayed = self.reader.request("check", self.machine, data, events)
        self.assertTrue(core.tree_equal(replayed, self.reader.read(self.machine, RAW)))
        rows = list(core.items(events))
        rows[2] = core.L("enter", dsl.word("Pair"))  # replace the Slot child
        with self.assertRaises(MechanicsError) as err:
            self.reader.request("check", self.machine, data, core.L(*rows))
        self.assertNotIsInstance(err.exception, Inconclusive)

    def test_insufficient_reader_budget(self):
        with self.assertRaises(Inconclusive):
            Reader(limit=1)
