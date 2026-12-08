import unittest
from math import prod
from cat89 import has_openspiel
try:
    import chess
except ImportError:
    chess = None
from examples.categorical.chess.generate import build
from petrell.categorical.game import Game
from petrell.categorical.adversarial import Adversarial


class DeclarativeChessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = Game.compile(build())
        cls.ai = Adversarial(cls.game, depth=1)
        cls.initial = cls.game.initial_state()

    def test_initial_perft(self):
        for depth, expected in ((1, 20), (2, 400), (3, 8902)):
            count, _ = self.ai.program.perft(self.initial.values, 0, depth)
            self.assertEqual(count, expected)

    def test_initial_search(self):
        # Search entirely in C, then confirm the root against the original
        # interpreter and a committed move with the same state.
        game = self.game
        state = self.initial
        menu = game.decisions(state, "white")
        self.assertEqual(len(menu), 20)
        command, result = self.ai.choose(state, menu)
        self.assertIn(command, menu)
        self.assertIsNotNone(result.value)
        after, _ = game.execute(state, command)
        self.assertEqual(game.current_controller(after), "black")

    def imported(self, board):
        spec = self.game.spec
        values = list(self.initial.values)
        dynamic = {
            "board": [("white_" if p.color else "black_") + chess.piece_name(p.piece_type)
                      if p else "empty" for p in (board.piece_at(i) for i in chess.SQUARES)],
            "turn": ["white" if board.turn else "black"],
            "king_square": [chess.square_name(board.king(c)) for c in (chess.WHITE, chess.BLACK)],
            "rights": [check(c) for c in (chess.WHITE, chess.BLACK)
                       for check in (board.has_kingside_castling_rights,
                                     board.has_queenside_castling_rights)],
            "ep_active": [board.ep_square is not None],
            "ep_square": [chess.square_name(board.ep_square) if board.ep_square is not None else "a1"],
            "halfmove": [str(min(board.halfmove_clock, 150))],
            "draw_claimed": [False],
        }
        for i, f in enumerate(spec.fields):
            if f.name in dynamic:
                values[i] = tuple(spec.encode(f.returns, v) for v in dynamic[f.name])
        return tuple(values)

    def uci(self, action):
        spec = self.game.spec
        for rule in spec.rules:
            bound = prod(spec.size(t) for _, t in rule.params)
            if action >= bound:
                action -= bound
                continue
            row = {}
            for name, typ in reversed(rule.params):
                action, i = divmod(action, spec.size(typ))
                row[name] = spec.decode(typ, i)
            if rule.name == "promote":
                return row["m"] + {"queen": "q", "rook": "r", "bishop": "b",
                                   "knight": "n"}[row["p"]]
            if rule.name in ("move", "en_passant"):
                return row["m"]
            if rule.name == "castle":
                rank = "1" if row["a"] == "white" else "8"
                return "e" + rank + ("g" if row["k"] == "king_side" else "c") + rank
            return rule.name
        raise AssertionError("unknown action ID")

    @unittest.skipIf(chess is None, "optional independent python-chess oracle")
    def test_move_oracle(self):
        positions = [
            chess.STARTING_FEN,
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
            "k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
            "4k3/P6r/8/8/8/8/7p/4K3 w - - 0 1",
            "r3k2r/8/8/8/2b5/8/8/R3K2R w KQkq - 0 1",
            "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1",
            "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
        ]
        for fen in positions:
            with self.subTest(fen=fen):
                board = chess.Board(fen)
                values = self.imported(board)
                expected = {m.uci(): m for m in board.legal_moves}
                actual = {self.uci(i): i for i in self.ai.program.actions(values, 0)}
                self.assertEqual(set(actual), set(expected))
                for uci, move in expected.items():
                    board.push(move)
                    successor, revision = self.ai.program.child(values, 0, actual[uci])
                    self.assertEqual(revision, 1)
                    self.assertEqual(successor, self.imported(board), uci)
                    board.pop()

    @unittest.skipUnless(has_openspiel(), "optional OpenSpiel provider")
    def test_chess_openspiel(self):
        values = self.initial.values
        program = self.ai.program
        native = program.search(values, 0, provider="native", depth=2)
        external = program.search(values, 0, provider="openspiel", depth=2)
        self.assertAlmostEqual(native.value, external.value, places=12)
        self.assertIn(external.action, program.actions(values, 0))
        self.assertEqual(native.exact, external.exact)

    @unittest.skipIf(chess is None, "optional independent python-chess oracle")
    def test_mate_in_one(self):
        board = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
        values = self.imported(board)
        providers = ("native", "openspiel") if has_openspiel() else ("native",)
        for provider in providers:
            result = self.ai.program.search(values, 0, provider=provider, depth=2)
            move = chess.Move.from_uci(self.uci(result.action))
            self.assertIn(move, board.legal_moves)
            board.push(move)
            self.assertTrue(board.is_checkmate())
            self.assertEqual(result.value, 1)
            board.pop()
