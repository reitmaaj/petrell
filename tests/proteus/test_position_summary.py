"""Exercise the negotiated position protocol through the public host API."""
from pathlib import Path
import unittest
from unittest.mock import patch

from petrell.loader import Language, Package, reader_service
from petrell.mechanics import Inconclusive, MechanicsError, Session
from petrell.proteus import Engine, prepare_controller


NIM = Path(__file__).resolve().parents[2] / 'examples/proteus/nim/game.json'


class PositionSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        package = Package.open(NIM)
        cls.prepared = Language(package, reader_service()).prepare(package.scenario)

    def test_one_evaluation_per_commit_even_with_public_queries(self):
        game = Engine(self.prepared)
        with patch.object(game, 'execute', wraps=game.execute) as execute:
            live = Session.start(game)
            before = live.state
            self.assertEqual(game.turn(before), 'white')
            self.assertEqual(game.decisions(before, 'white'), ('1', '2'))
            self.assertEqual(game.decisions(before, 'black'), ())
            self.assertEqual(game.observe(before, 'white')[0], 'white')
            live.act('white', '2')
            self.assertEqual(game.turn(live.state), 'black')
            self.assertEqual(game.decisions(live.state, 'black'), ('1', '2'))
            self.assertEqual(game.turn(before), 'white')
            self.assertEqual(game.decisions(before, 'white'), ('1', '2'))
        operations = [call.args[0][0] for call in execute.call_args_list]
        self.assertEqual(operations, ['init-position', 'observe-position',
                                      'advance-position', 'position'])

    def test_restore_revalidates_and_does_not_consume_a_serialized_summary(self):
        game = Engine(self.prepared)
        live = Session.start(game)
        saved = game.snapshot(live.state)
        self.assertEqual(set(saved), {'protocol', 'engine', 'state'})
        self.assertEqual(saved['state'], ['white', 'black', ['t'] * 5])
        with patch.object(game, 'execute', wraps=game.execute) as execute:
            restored = game.restore(saved)
            self.assertEqual(game.turn(restored), 'white')
            self.assertEqual(game.decisions(restored, 'white'), ('1', '2'))
            with self.assertRaisesRegex(MechanicsError, 'view pattern does not match'):
                game.restore({**saved, 'state': ['white']})
            self.assertEqual(game.turn(restored), 'white')
        self.assertEqual([call.args[0][0] for call in execute.call_args_list],
                         ['position', 'position'])

    def test_rejection_and_failed_reply_leave_the_position_reusable(self):
        game = Engine(self.prepared)
        live = Session.start(game)
        before = live.state
        _, _, payload = game._position(before)
        for actor, choice in (('black', '2'), ('white', '3')):
            with self.assertRaisesRegex(MechanicsError, 'inadmissible'):
                game.advance(before, actor, choice)
            self.assertEqual(game._with_position('advance-position', before, payload, actor, choice),
                             game.core.L('reject'))
        malformed = game.core.L('position', 'black', game.core.L('1', '1'), None)
        fake = game.core.L('ok', before, malformed)
        with patch.object(game, 'execute', return_value=fake):
            with self.assertRaisesRegex(MechanicsError, 'distinct'):
                live.act('white', '2')
        with patch.object(game, 'execute', side_effect=game.core.Limit('advance budget')):
            with self.assertRaises(Inconclusive):
                live.act('white', '2')
        self.assertIs(live.state, before)
        self.assertEqual(game.decisions(before, 'white'), ('1', '2'))

    def test_interleaved_sessions_cannot_reuse_another_positions_payload(self):
        game = Engine(self.prepared)
        first, second = Session.start(game), Session.start(game)
        first.act('white', '2')
        first.act('black', '2')
        # Both sessions offer White the turn, but only one permits taking two.
        self.assertEqual(game.decisions(first.state, 'white'), ('1',))
        self.assertEqual(game.decisions(second.state, 'white'), ('1', '2'))
        _, _, payload = game._position(second.state)
        for op, args in [('observe-position', ('white',)), ('advance-position', ('white', '2'))]:
            with self.subTest(op=op), self.assertRaisesRegex(MechanicsError, 'stale position'):
                game._with_position(op, first.state, payload, *args)
        first.act('white', '1')
        second.act('white', '2')
        self.assertIsNone(game.turn(first.state))
        self.assertEqual(game.observe(first.state, 'black'), ['black', [], 'white'])
        self.assertEqual(game.observe(second.state, 'white'), ['black', ['t'] * 3, []])

    def test_malformed_success_cannot_replace_cached_position(self):
        game = Engine(self.prepared)
        live = Session.start(game)
        state = live.state
        original = game._position(state)
        L = game.core.L
        for result in (L('ok', state),
                       L('ok', state, L('position', 'p', None, None)),
                       L('ok', state, L('position', None, L('x'), None)),
                       L('ok', state, L('other', 'p', L('x'), None)),
                       L('ok', state, L('position', '', L('x'), None)),
                       L('ok', ('invalid', 'tail'), L('position', None, None, None))):
            with self.subTest(result=result), patch.object(game, 'execute', return_value=result):
                with self.assertRaises(MechanicsError):
                    live.act('white', '1')
                self.assertIs(live.state, state)
                self.assertIs(game._position(state), original)

    def test_summary_replies_after_capability_calls(self):
        # Exercise the generic adapter independently of the transitions formalism.
        src = """
        artifact game : T {
          entry(q) :=
            if fst(snd(q)) = "init-position" then
              ["ok", "start", ["position", "a", ["run"], "private"]]
            else if fst(snd(q)) = "advance-position" then ["call", "echo", "x", "k"]
            else if fst(snd(q)) = "resume" then
              if fst(snd(snd(snd(q)))) = "x" then
                ["ok", "done", ["position", [], [], []]]
              else ["!invalid", "unexpected answer"]
            else ["reject"]
        }
        """
        prepared = prepare_controller(src, [], position_protocol='position-v1')
        self.assertNotEqual(prepared.identity, prepare_controller(src, []).identity)
        for answer in ('x', 'bad'):
            game = Engine(prepared, capabilities={'echo': ('v1', lambda _: answer)})
            live = Session.start(game)
            if answer == 'x':
                live.act('a', 'run')
                self.assertIsNone(game.turn(live.state))
                self.assertEqual(live.state, 'done')
            else:
                with self.assertRaisesRegex(MechanicsError, 'unexpected answer'):
                    live.act('a', 'run')
                self.assertEqual(live.state, 'start')
                self.assertEqual(game.decisions(live.state, 'a'), ('run',))
