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

## Proteus execution experiment

From the Petrell root, add the Vanilla Proteus checkout to `PYTHONPATH`.
The comparison also uses Petrell's regular cat89 binding (`make binding`).
Interactive play needs only Python and Proteus.

```sh
export PYTHONPATH="/path/to/proteus${PYTHONPATH:+:$PYTHONPATH}"
just test-proteus-nim
just play-proteus-nim native-m
```

Choose `direct-t`, `specialized-t`, or `native-m` for two-player play.
The same T program supplies legal moves and transitions. Proteus's
specializer binds the removal table once. The native M path checks the
translation chain before running the compiled rules.

The comparison covers 26 positions, both declared moves and an unknown move,
and an eight-turn replay against the existing Petrell game. It also checks
that specializing to a take-one-only configuration changes legality and
that substituting a different M target invalidates the chain.
