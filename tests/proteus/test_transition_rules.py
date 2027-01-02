"""Exercise the evaluator independently of the compiler, then check rule sources."""
from pathlib import Path
import unittest

from proteus_bootstrap import core, relations, source

from petrell import loader
from petrell.mechanics import Inconclusive, MechanicsError, Session
from petrell.proteus import Engine, _decode, _encode


RULES = Path(__file__).resolve().parents[2] / "formalisms/transitions"


def lit(value):
    return ["lit", value]


def slot(index):
    return ["slot", ["t"] * index]


class EvaluatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (RULES / "controller.proteus").read_text(encoding="utf-8")
        cls.program = relations.parts(source.parse(text)[0].native)[2]

    def query(self, config, *request):
        arg = (_encode(core, config), _encode(core, request))
        return _decode(core, core.run(self.program, arg).value)

    def test_ordered_product_and_guards_before_subtraction(self):
        # Two state slots, then (value, spelling) for each of X and Y.
        def domain(*numbers):
            return [[["t"] * n, str(n)] for n in numbers]

        start = ["open", ["t"] * 3]
        domains = [domain(4, 2, 3), domain(3, 4, 2)]
        guards = [[slot(2), slot(1)], [slot(2), slot(4)], [slot(4), slot(2)]]
        step = [[lit("open"), []], domains, guards, lit("pilot"), slot(5),
                [lit("done"), ["sub", slot(1), slot(4)]]]
        game = [start, [step], [[[lit("done"), []], lit("pilot")]], []]
        self.assertEqual(self.query(game, "init"), start)
        self.assertEqual(self.query(game, "decisions", start, "pilot"), ["2", "3"])
        self.assertEqual(self.query(game, "decisions", start, "guest"), [])
        for actor, choice in (("pilot", "4"), ("guest", "3")):
            self.assertEqual(self.query(game, "advance", start, actor, choice), ["reject"])
        for choice, remainder in (("2", ["t"]), ("3", [])):
            after = ["done", remainder]
            self.assertEqual(self.query(game, "advance", start, "pilot", choice), ["ok", after])
            self.assertEqual(self.query(game, "turn", after), [])
            self.assertEqual(self.query(game, "observe", after, "guest"), [after, "pilot"])
        # Dropping the bound admits X = Y = 4. Underflow must not silently skip a row.
        guards.pop(0)
        self.assertEqual(self.query(game, "init"), ["!invalid", "subtraction underflow"])

    def test_invalid_positions_are_distinct_from_rejected_actions(self):
        step = [[lit("open")], [], [], lit("p"), lit("go"), [lit("done")]]
        other = [*step[:3], lit("q"), lit("stay"), [lit("open")]]
        win = [[lit("open")], lit("p")]
        for steps, winners, reason in (
            ([], [], "no decisions or winner"),
            ([step, step], [], "duplicate decision ID"),
            ([step, other], [], "multiple enabled actors"),
            ([step], [win], "winner with enabled decisions"),
            ([], [win, [[[]], lit("q")]], "multiple winners"),
        ):
            with self.subTest(reason=reason):
                game = [["open"], steps, winners, []]
                self.assertEqual(self.query(game, "init"), ["!invalid", reason])


class RuleSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        formalism = loader.Formalism.open(RULES / "formalism.json")
        cls.language = loader.Language(formalism, loader.reader_service())

    def test_repeated_variables_generators_and_projection(self):
        program = self.language.prepare(
            b"initial (robin, robin, 3)\n"
            b"(P, P, N) -- P:D --> (P, D, N-X) where X in [10, 1], X <= N, D in [east, west]\n"
            b"winner (P, east, N) = P\nwinner (P, west, N) = P\n"
            b"view (P, D, N) = [D, repeat(f, N), winner]\n")
        game = Engine(program)
        session = Session.start(game)
        self.assertEqual(game.decisions(session.state, "robin"), ("east", "west"))
        session.act("robin", "west")
        # The numeric guard still holds, but (P, P, N) no longer matches.
        self.assertIsNone(game.turn(session.state))
        self.assertEqual(game.observe(session.state, "robin"), ["west", ["f", "f"], "robin"])
        with self.assertRaises(Inconclusive):
            Engine(program, limit=1).initialize()

    def test_translator_rejects_well_formed_syntax_with_invalid_bindings(self):
        raw = (b"initial (a)\n(a) -- a:X --> (X) where X in [b, c]\n"
               b"winner (b) = a\nwinner (c) = b\n")
        for old, new, reason in (
            (b"initial (a)", b"initial (A)", "initial tuple requires ground literals"),
            (b"--> (X)", b"--> (X, X)", "successor arity mismatch"),
            (b"--> (X)", b"--> (1)", "literal sort mismatch"),
            (b"[b, c]", b"[b, b]", "duplicate generator value"),
            (b"[b, c]", b"[b, 1]", "generator requires literals of one sort"),
            (b"[b, c]", b"[b, c], X in [a]", "generator requires a fresh variable"),
            (b"winner (b) = a", b"winner (b) = X", "unbound variable"),
            (b"= b\n", b"= b\nview (X) = [unknown(X, 2)]\n", "unsupported view function"),
        ):
            with self.subTest(replacement=new), self.assertRaisesRegex(
                    MechanicsError, "translator rejected: " + reason):
                self.language.prepare(raw.replace(old, new))

    def test_invalid_successor_leaves_live_session_unchanged(self):
        game = Engine(self.language.prepare(
            b"initial (a)\n(a) -- player:X --> (X) where X in [b, reject]\n"
            b"(a) -- player:12 --> (reject)\nwinner (reject) = player\n"))
        session = Session.start(game)
        self.assertEqual(game.decisions(session.state, "player"), ("b", "reject", "12"))
        before = game.snapshot(session.state)
        with self.assertRaisesRegex(MechanicsError, "no decisions or winner"):
            session.act("player", "b")
        self.assertEqual(game.snapshot(session.state), before)
        session.act("player", "reject")
        self.assertIsNone(game.turn(session.state))
