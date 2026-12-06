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
--world-budget, --brain-budget and --seed to customize the demo. This is a local CLI, not a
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
Previously committed rounds remain applied; quitting before a round's barrier
discards that round's staged brain choices. By default each brain selects at
most one transition per round. --brain-budget N permits several successive
private rewrites, with 0 committing early. After every brain commits, the world
resolves all requests in parallel waves. The REPL runs without a round limit
by default; --rounds N restores a finite limit. It exits at quiescence, or stops
with a diagnostic if a world phase exhausts its budget while transitions remain.
The default world budget is 100 waves per phase.

## Larger example: The ruined observatory

    python -m petrell --world examples/observatory/world.pmr --brain examples/observatory/brain.pmr

A six-room adventure for Alice and Bob featuring private discoveries, scarce
components, repair, a locked vault and competition for a unique relic.
The world uses PMR with positive Horn guards; the brains use vanilla PMR. See [the scenario guide](examples/observatory/README.md)
and [recorded playthroughs](examples/observatory/runthroughs/README.md).

## PMR

Syntax follows [libpmr89 text v1](https://github.com/reitmaaj/libpmr89/blob/main/spec/pmr89-text-spec.md):
quoted JSON strings and signed decimal integers are constants; identifiers in
term position are variables. Nullary predicates require parentheses. Repeated
facts and patterns express multiplicity. Empty rule sides are permitted.
No comments, negation, arithmetic or fresh variables. Positive Horn clauses
extend the text syntax as described below.

    coin("player").
    coin("player").
    coin(P), coin(P) -> sword(P).

parse returns a Document; format_document prints canonical facts, clauses and
rules. infer enumerates ground transitions using a predicate/arity index and
backtracking. apply returns a new Counter, consuming and producing the summed
multisets atomically. Only pre-batch resources and guards enable a batch.
Callers must supply actual inferred transitions; low-level apply checks
groundness and sufficiency, not rule membership.

## Positive Datalog

    passage("a", "b").
    passage("b", "c").
    at("alice", "a").

    reachable(X,Y) :- passage(X,Y).
    reachable(X,Z) :- reachable(X,Y), passage(Y,Z).

    at(P,X), reachable(X,Y) -> at(P,Y).

Predicates appearing in a Horn head (identified by name and arity) are IDB
relations. They cannot appear as initial facts or rewrite outputs. All other
predicates are EDB resources. Horn bodies observe the set-valued support of the
multiset, not multiplicities. Clauses have one head, a nonempty positive body
and no head-only variables. An IDB atom on a rewrite's left side is a shared,
nonconsuming guard. Guards may also bind variables. Repeating a guard does not
require another resource; repeating an EDB atom does.

The evaluator recomputes the least fixed point for each snapshot, including
the initial one and every world wave. Removing the last supporting resource
automatically invalidates dependent conclusions; derived atoms never enter the
authoritative multiset. No separate retraction rules or persistence semantics
are required. The same optional Horn fragment is available to each brain.

API: closure(state, doc.clauses) returns only derived atoms;
infer(state, doc.rules, doc.clauses) enumerates instances; apply(state, *batch,
clauses=doc.clauses) rechecks all guards against the pre-state. Transition.lhs
contains only consumable atoms; Transition.guards contains derived tests.
Game.derived(component) exposes the local closure.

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

Game.round stages independent local deliberation using frozen world inputs.
Each brain may rewrite its own state up to brain_budget times; its outgoing
messages are buffered. After every brain commits, staged states and messages
are published together. The world then executes maximal compatible batches of
distinct enabled instances, each computed from one pre-wave snapshot. Guards
do not reserve resources; all consuming atoms, even if reproduced, do. Writes
in one wave cannot enable a transition in that same wave. A read guard and
a concurrent write may coexist under snapshot semantics.

A selector chooses one compatible candidate at a time until no candidate fits;
the default chooses the first, the demo uses seeded random selection. This is
greedy maximality over distinct instances, not maximum-cardinality or uniform
random sampling of batches. Each instance fires at most once per wave. World
responses remain buffered until the world reaches quiescence. If world_budget
waves are exhausted, the API retains the unpublished responses and refuses a
new round until world_phase resumes and finishes. world_phase returns the
number of waves. Manual Game.step remains an immediate single-transition API
outside the synchronized scheduler.

The initial world phase runs before the first player turn. Semantic simultaneity
does not require threads: the hot-seat UI collects choices sequentially, but
earlier choices cannot affect later brains' local options within the round.

## Scope

Single-process, single-threaded proof of concept, in-memory only. No
networking, durable transactions, authentication, process isolation, general
planning or incremental Datalog maintenance. Private menus do not constitute a
security boundary; the host and game rules are trusted. Repeated rules can
accumulate facts or loop. Enumeration can grow combinatorially, and recursive
matching is bounded by the Python recursion limit. The parser uses Python's
Unicode tables and character-based diagnostics rather than libpmr89's byte
offsets. Rule options and printed multiplicities are materialized by the CLI.

The Horn evaluator uses naive finite fixed-point iteration; there is no incremental
view maintenance or join optimizer. Parallelism is semantic, not multithreaded.
