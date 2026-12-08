# Declarative Nim

Take one or two tokens from a pile of twelve; whoever takes the last token
wins. All rules, state, terminal utility and controller live in game.json.
The generic native search provider chooses the computer's action.

    python -m petrell.categorical examples/categorical/nim/game.json --human white --ai native --depth 12 --rounds 12
    python -m petrell.categorical examples/categorical/nim/game.json --human white --ai openspiel --depth 12 --rounds 12
    python -m petrell.categorical examples/categorical/nim/game.json --human white --ai mcts --simulations 2048 --rounds 12

The last two require the optional OpenSpiel binding. The same transition
specification executes with all three providers. The default compiles the declarative model into libcat89's native game
program, including speculative execution and evaluation. Use
--search-model callback for the independent migration oracle.
