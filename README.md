# Petrell

Proof-of-concept multiplayer adventure engine using communicating parameterized
multiset rewriting (PMR) instances. Python 3.9+, standard library only.

## Run

    python -m petrell
    python -m petrell --format examples/world.pmr
    python -m unittest discover -s tests -v

The default game is a two-player hot-seat treasure race. Both players receive
private observations, then independently choose whether to request the same
treasure. The world resolves competing requests and sends success or failure.
The example world explicitly names Alice and Bob; custom player names require
a corresponding world document. Use --world, --brain, --players, --rounds,
--world-budget and --seed to customize the demo. This is a local CLI, not a
secure multiplayer UI.

## REPL

The default CLI prints one brain's enabled ground transitions at a time:

    alice:
    1. ready(), recv("world", "treasure", "cave") -> send("world", "take", "cave"), waiting().
    2. ready(), recv("world", "treasure", "cave") -> passed().
    0. pass (q to quit)
    alice> 1

Select a numbered action, then the next eligible brain receives its menu and
name prompt. Players with no options are skipped. Invalid input retries the
same menu; 0 passes, and q, quit, :quit, EOF or Ctrl-C exits immediately.
Previously committed actions remain applied. After one turn per eligible brain,
the world resolves requests before the next round. The REPL runs without a
round limit by default; --rounds N restores a finite limit. It exits when all
brains have no available transitions and the world is quiescent, or stops
with a diagnostic if a world phase reaches its budget while transitions remain.
The default world budget is 100 transitions per phase. Game.round and the PMR
core are unchanged.

## Larger example: The ruined observatory

    python -m petrell --world examples/observatory/world.pmr --brain examples/observatory/brain.pmr

A six-room adventure for Alice and Bob featuring private discoveries, scarce
components, repair, a locked vault and competition for a unique relic.
All mechanics use vanilla PMR. See [the scenario guide](examples/observatory/README.md)
and [recorded playthroughs](examples/observatory/runthroughs/README.md).

## PMR

Syntax follows [libpmr89 text v1](https://github.com/reitmaaj/libpmr89/blob/main/spec/pmr89-text-spec.md):
quoted JSON strings and signed decimal integers are constants; identifiers in
term position are variables. Nullary predicates require parentheses. Repeated
facts and patterns express multiplicity. Empty rule sides are permitted.
No comments, negation, guards, arithmetic, fresh variables or Datalog.

    coin("player").
    coin("player").
    coin(P), coin(P) -> sword(P).

parse returns a Document; format_document prints canonical facts and rules.
infer enumerates ground transitions using a predicate/arity index and
backtracking. apply returns a new Counter, consuming and producing the summed
multisets atomically. Only pre-batch resources enable a batch. Callers must
supply actual inferred transitions; the low-level apply function checks
groundness and sufficiency, not rule membership.

## Architecture

Each component has its own multiset and rules. Game.options(component) reads
only the local state. Game.step validates local admissibility and routes any
produced send(destination, topic, ...) atoms, removing them from the sender
and adding recv(sender, topic, ...) to the recipient. The sender identity is
assigned by the router. World-to-brain and brain-to-world routes are allowed;
brain-to-brain communication must go through the world. Invalid routes fail
before committing changes. All rules are trusted game content.

A brain rule may emit an action request:

    ready(), recv("world","treasure",L)
        -> send("world","take",L), waiting().

The authoritative world validates and resolves it:

    recv(P,"take",L), at(P,L), treasure(L)
        -> at(P,L), empty(L), owns(P,L), send(P,"won",L).

See examples/world.pmr for the competing request failure rule.

Game.round invokes a human or AI selector once per brain with its local
state snapshot and options, then runs up to world_budget world transitions.
The world selector defaults to the first option; the demo uses seeded random
selection. Messages are delivered synchronously upon successful transition.
Players can pass. The scheduler is deliberately bounded, not a fixed point.

## Scope

Single-process, single-threaded proof of concept, in-memory only. No
networking, durable transactions, authentication, process isolation, general
planning or automatic truth maintenance. Private menus do not constitute a
security boundary; the host and game rules are trusted. Repeated rules can
accumulate facts or loop. Enumeration can grow combinatorially, and recursive
matching is bounded by the Python recursion limit. The parser uses Python's
Unicode tables and character-based diagnostics rather than libpmr89's byte
offsets. Rule options and printed multiplicities are materialized by the CLI.
