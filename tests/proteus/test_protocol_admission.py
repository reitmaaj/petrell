"""Admission of finite role tables through the checked reader and T translator."""
from pathlib import Path
import unittest

from petrell.loader import Formalism, Language, reader_service
from petrell.mechanics import MechanicsError


DEFINITION = Path(__file__).resolve().parents[2] / "formalisms/protocols/formalism.json"
CHOICE = """player a as peer
role peer
  initial (open)
  view (X) = X
  (open) ◇ go → (done)
"""
INBOX = """player a, b as peer
auto c as sink
channel a, b → c : note
role peer
  initial (idle)
  view (X) = X
role sink
  initial (idle)
  view (X) = X
  (idle) ← [a.note(x), b.note(y), a.note(z)] → (done)
"""


class ProtocolAdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.language = Language(Formalism.open(DEFINITION), reader_service())

    def translate(self, source):
        return self.language.translate(source.encode("utf-8"))

    def reject(self, source, reason="translator rejected"):
        # A syntax error, runtime fault or exhausted budget cannot satisfy this check.
        with self.assertRaisesRegex(MechanicsError, reason):
            self.translate(source)

    def test_role_bindings_and_local_state(self):
        self.translate(CHOICE)
        for old, new in (
            ("as peer", "as other"),
            ("player a", "player a, a"),
            ("(done)", "(done, extra)"),
            ("(done)", "(Y)"),
            ("(X) = X", "(open) = open"),  # no projection at the successor
            ("(X) = X", "(X) = X\n  view (done) = done"),
        ):
            with self.subTest(change=new):
                self.reject(CHOICE.replace(old, new))

    def test_action_keys_and_finite_domains(self):
        for label in ("[]", "defer"):
            with self.subTest(label=label):
                self.reject(CHOICE.replace("◇ go", "◇ " + label))
        for tests in ("X ∈ [l, l]", "X ≠ r, X ∈ [l, r]"):
            with self.subTest(tests=tests):
                self.reject(CHOICE.replace("◇ go", "◇ X").rstrip() + " where " + tests + "\n")
        self.reject(CHOICE + "  (open) ◇ go → (done)\n", r"translator rejected.*peer clause \d+.*go")

    def test_invalid_literals_cannot_hide_behind_an_empty_expansion(self):
        for move in ("◇ defer → (done)", "◇ [] → (done)", "◇ go → (done) send q.note(x)"):
            with self.subTest(move=move):
                self.reject(CHOICE.replace("◇ go → (done)", move + " where a ≠ a"))

    def test_same_view_requires_same_ordered_menu_for_players(self):
        game = """player a as peer
role peer
  initial (left)
  view (X) = [hidden]
  (left) ◇ X → (right) where X ∈ [red, blue]
  (right) ◇ X → (left) where X ∈ [blue, red]
"""
        self.reject(game)
        self.translate(game.replace("player a", "auto a"))

    def test_channels_and_receive_only_rules(self):
        self.reject(CHOICE.replace("(done)", "(done) send a.note(x)"))
        self.reject(INBOX.replace("channel a, b", "channel a"))
        declared = INBOX.replace("role peer", "channel c → a : reply\nrole peer")
        self.reject(declared.replace("(done)", "(done) send a.reply(x)"))

    def test_inbox_keys_preserve_multiplicity_and_per_sender_order(self):
        # Moving b's message alone leaves the same inbox. Reordering a's
        # messages or adding a second copy of one of them changes the key.
        self.reject(INBOX + "  (idle) ← [b.note(y), a.note(x), a.note(z)] → (done)\n")
        self.translate(INBOX +
                       "  (idle) ← [a.note(z), a.note(x), b.note(y)] → (done)\n"
                       "  (idle) ← [a.note(x), a.note(x), a.note(z), b.note(y)] → (done)\n")
