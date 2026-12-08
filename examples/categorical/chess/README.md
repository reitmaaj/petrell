# Declarative chess benchmark (initial increment)

The authoring generator emits a data-only Petrell specification. The
existing game loop and libcat89 game_program execute it without a
chess-specific move generator or solver. Native alpha-beta and optional
OpenSpiel alpha-beta/MCTS share the same model.

    python -m examples.categorical.chess.generate
    python -m examples.categorical.chess.perft --depth 3
    python -m petrell.categorical build/chess/game.json --human white --ai native --depth 2 --rounds 200
    python -m petrell.categorical build/chess/game.json --human white --ai openspiel --depth 2 --rounds 200

Rules include ordinary piece movement, captures, pawn double steps,
promotion to any permitted piece, en passant, both castling sides,
self-check rejection, checkmate and stalemate, halfmove counting and
50-move draw claims for the current state. The benchmark additionally
declares a 75-move draw and bare-kings draws.

This is not a complete FIDE implementation: repetition, prospective
50-move claims, full dead-position detection, checkmate precedence at
the 75-move threshold, resignations, clocks and SAN/PGN remain absent.
A fixed maximum game length guards search. The symbolic CLI displays
numbered declared decisions rather than a dedicated chess UI. The
evaluation uses material, modest piece placement bonuses and check;
playing strength and search throughput require measurement.

The optional python-chess dependency serves only as a testing oracle:

    python -m pip install python-chess
    python -m unittest discover -s tests/categorical -p test_chess_native.py -v

The native perft gate checks 20, 400 and 8902 from the starting position.
An optional OpenSpiel differential test compares depth-2 position values;
a forced mate-in-one checks terminal utility versus heuristic evaluation.
The oracle checks legal actions and all successor fields on positions
covering both castling sides, promotion, en passant, pinned en passant,
checkmate and stalemate. It is not imported by the game engine.
