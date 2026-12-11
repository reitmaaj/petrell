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

Choose `direct-t`, `specialized-t`, `native-m`, or `native-lambda` for two-player play.
The same T program supplies legal moves and transitions. Proteus's
specializer binds the removal table once. The native M path checks the
translation chain before running the compiled rules.

The comparison covers 26 positions, both declared moves and an unknown move,
and an eight-turn replay against the existing Petrell game. It also checks
that specializing to a take-one-only configuration changes legality and
that substituting a different M target invalidates the chain.

## Play against a computation provider

Install the Python dependency for your chosen provider in the same interpreter
you use to run Petrell. Choose `z3-solver` for `z3`, `scipy` for `highs`,
or `ortools` for `cp_sat`.

```sh
python3 -m pip install z3-solver
just play-proteus-nim-solver z3 native-m black
just test-proteus-nim-solver z3
```

The computer builds its game graph by asking the selected Proteus runtime
for legal moves and successors. Petrell sends one bounded integer-linear
problem to the provider to find a winning move. When every legal move loses,
the model chooses the smallest removal. Solver errors or unresolved results
stop the turn. Use `PYTHON` to select a different interpreter.

The solver test compares every backend and each pile size from zero to
twelve with an independent backward-induction oracle, for both the take-one
and take-one-or-two rules.

## Swap the source formalism

`native-lambda` runs independently authored Lambda rules through Proteus's
native Lambda runner. It uses the same game observations and solver adapter
as the T source.

```sh
just play-proteus-nim-solver highs native-lambda black
just test-proteus-nim-roots highs
```

The root check compares complete solver requests and selected moves at every
pile for both removal tables, then replays both games. It disables the T
evaluator and M VM while Lambda produces its solver input. This swaps the
game's source formalism. The Proteus bootstrap seed is outside this check.

### Independent formalism and solver replacement

With the Proteus checkout on `PYTHONPATH`, run:

```sh
PYTHONPATH=../proteus:. python3 examples/categorical/nim/proteus_nim.py --verify-portability
```

The check pairs the direct T rules and the independently authored Lambda
rules with bottom-up and depth-first solvers. Both solvers use the same
ranked game graph contract, and each completed answer supplies a
winning/losing label for every reachable position. The checker verifies
every label and the selected move. The cases cover all piles from 0 to 12
for the move sets `{1, 2}` and `{1}`.

The rules agree on the contract because each removal step consumes one
token from the pile and one from the requested quantity. Induction on the
quantity gives the unique remainder when enough pile tokens exist, and
rejection otherwise. T tests removals while enumerating legal moves.
Lambda builds the legal-successor table first and projects its move names.
With distinct positive move quantities, both yield exactly the configured
legal removals, each to a strictly smaller pile. This argument concerns
the rule mapping. The executable matrix checks the shipped implementations.
