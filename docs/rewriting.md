# Rewriting logic engine (experimental)

Install and run from the repository root:

    python3 -m pip install -r requirements-rewriting.txt
    python3 -m petrell.rewriting examples/rewriting/treasure/game.json
    python3 -m petrell.rewriting examples/rewriting/economy/game.json --human none --seed 7
    python3 -m petrell.rewriting examples/rewriting/treasure/game.json --verify exclusive
    python3 -m unittest discover -s tests/rewriting -v

The optional engine uses native Maude terms and strategies. The other engines
do not import Maude. The CLI is symbolic; game-specific mechanics never run
in Python.

## Authoring

A JSON manifest names an ordered list of Maude sources, the final module,
initial term and resolution strategy. The scenario implements these
protocol sorts and operations, with exact result sorts (no subsorts in V1):

    turn : World -> Actor
    finished : -> Actor
    observe : World Actor -> View
    options : View -> Choices
    nil : -> Choices
    cons : Action Choices -> Choices
    request : World Actor Action -> World

Terminal worlds must supply observe(W, finished) as a public terminal summary.

The resolution strategy transforms the request term into a complete next
World. It must return finite solutions; the engine samples uniformly from
enumerated strategy results, not necessarily distinct states or derivations.
It rejects overflow rather than silently truncating the distribution.
Scenario authors specify which outcomes are possible and their scheduling.
The generic autonomous CLI selector samples intentions; richer agents can
implement their own deliberation and scheduling inside the theory.

Treasure demonstrates simultaneous intent semantics via hidden staged
submission, not concurrent Python threads. Economy uses conditional
rewrites and associative-commutative inventory matching.

## Replay and verification

    python3 -m petrell.rewriting examples/rewriting/treasure/game.json --human none --journal play.jsonl
    python3 -m petrell.rewriting examples/rewriting/treasure/game.json --replay play.jsonl

The journal records the theory source digest, pre/post terms, intention and
outcome indices. Replay recomputes strategy outcomes and checks native term
equality before committing. This is a strategy-result witness, not a full
proof object. It assumes deterministic equational reduction and stable
strategy enumeration. The digest covers the manifest and listed sources,
not the Maude version or transitive imports; pin these for durable replay.

The --verify option takes a unary Maude predicate World -> Bool. It performs
bounded breadth-first exploration of *interactive* committed states,
checking each reachable state. Exit 0 means the reachable graph exhausted
within bounds, 1 means a counterexample or error, 2 means cutoff. This is
not general Maude LTL model checking and does not check intermediate states,
information-flow hyperproperties or fairness.

## Limits

Trusted local specifications only. Maude is process-global: one scenario
per process. Result, turn and exploration limits are not execution-time
limits; nonterminating equations or strategies can block. No network
security, crash-atomic journal, native proof trace, full LLM presentation,
generic timed actor library or Interregnum port yet. Maude's native library
is GPL-2.0; assess redistribution obligations before bundling binaries.
