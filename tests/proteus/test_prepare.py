import unittest
from unittest.mock import patch

from proteus_bootstrap import core, relations, source

from petrell.mechanics import Inconclusive, MechanicsError, Session
from petrell.proteus import Engine, prepare_controller


# The entire input pair is observable, including the shape of the fixed tail.
PAIR = 'artifact game : T { entry(q) := [fst(q), snd(q)] }'
CONTROLLER = """
artifact game : T {
  entry(q) := run([fst(q), snd(q)]);
  def run(x) :=
    if fst(fst(snd(x))) = "init" then "open"
    else if fst(fst(snd(x))) = "turn" then
      if fst(snd(fst(snd(x)))) = "open" then "p" else []
    else if fst(fst(snd(x))) = "observe" then fst(snd(fst(snd(x))))
    else if fst(fst(snd(x))) = "decisions" then fst(x)
    else if fst(fst(snd(x))) = "advance" then ["ok", "closed"]
    else ["reject"]
}
"""


class PrepareTests(unittest.TestCase):
    def test_exact_input_pair(self):
        raw = source.parse(PAIR)[0].native
        cfg = core.L("a", core.L("b", "c"))
        prepared = prepare_controller(PAIR, ["a", ["b", "c"]])
        for request in (core.L("init"), core.L("advance", "s", "p", "a")):
            direct = relations.execute(raw, (cfg, request))
            self.assertEqual(direct, core.L(cfg, request))
            self.assertEqual(relations.execute(prepared.native, request), direct)
            self.assertNotEqual(direct, relations.execute(raw, core.L(cfg, request)))

    def test_checked_routes_consume_the_prepared_controller(self):
        prepared = prepare_controller(CONTROLLER, ["a", "b"])
        direct = source.parse(CONTROLLER)[0].native
        for route in (None, "TM", "TL"):
            with self.subTest(route=route):
                engine = Engine(prepared, route=route, limit=8_000_000)
                for request in (["init"], ["turn", "open"], ["observe", "open", "p"],
                                ["decisions", "open", "p"], ["advance", "open", "p", "a"],
                                ["turn", "closed"]):
                    expected = relations.execute(direct, (core.L("a", "b"), core.L(*request)))
                    self.assertEqual(engine._invoke(*request), expected)
                session = Session.start(engine)
                saved = engine.snapshot(session.state)
                self.assertEqual(engine.decisions(session.state, "p"), ("a", "b"))
                session.act("p", "a")
                self.assertIsNone(engine.turn(session.state))
        other = Engine(prepare_controller(CONTROLLER, ["a"]), route="TL", limit=8_000_000)
        with self.assertRaises(MechanicsError):
            other.restore(saved)

    def test_preparation_fails_before_play(self):
        with self.assertRaises(Inconclusive):
            prepare_controller(PAIR, [], limit=1)
        with self.assertRaises(MechanicsError):
            prepare_controller(PAIR, [1])
        with self.assertRaises(MechanicsError):
            prepare_controller('artifact game : Lambda { entry(q) := q }', [])
        with patch.object(relations, "parts", return_value=("T", core.L("s"), None)):
            with self.assertRaisesRegex(MechanicsError, "depth zero"):
                prepare_controller(PAIR, [])
