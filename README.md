# Petrell

Declarative simulation and multiplayer adventure framework with three independent engines.

| Engine | Entry point | Mechanics |
| --- | --- | --- |
| PMR+Datalog | `python -m petrell` | Communicating multisets, positive Horn closure and simultaneous rewriting |
| Categorical | `python -m petrell.categorical` | Structured state and native libcat89 computations |
| LLM-declarative | `python -m petrell.declarative` | Model-proposed transitions with structural validation and a SQLite journal |

The PMR+Datalog engine remains dependency-free (Python 3.9+). The categorical
engine requires the native binding; the LLM-declarative engine requires the optional
HTTP dependencies and a configured model. LLM presentation is separate from mechanics.
See [categorical authoring](docs/categorical.md) and [LLM-declarative authoring](docs/declarative.md).

## Run

    python -m petrell
    python -m petrell --format examples/world.pmr
    make test-pmr

The default game is a two-player hot-seat treasure race. Both players receive
private observations, then independently choose whether to request the same
treasure. The world resolves competing requests and sends success or failure.
The example world explicitly names Alice and Bob; custom player names require
a corresponding world document. Use --world, --brain, --players, --rounds,
--world-budget, --brain-budget and --seed to customize the demo. This is a local CLI, not a
secure multiplayer UI.

## Computation participants

PMR/Datalog networks can delegate solver problems through declarative relation
bindings. HiGHS, Z3 and CP-SAT implement a shared bounded integer-linear
contract; Z3 also accepts SMT-LIB constraints. The computation API has no
dependency on a world formalism and solver packages are optional.

    python -m pip install -r requirements-computation.txt
    python -m examples.computation --provider highs
    python -m examples.computation --provider cp_sat
    python -m examples.computation --provider z3

See [computation API and authoring](docs/computation.md).

## Create your own game

Start with the [game-authoring HOWTO](docs/game-howto.md): build a complete
two-player game from scratch using world rules, player brains, Datalog guards,
message passing and optional natural-language presentation.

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

## Eight-player melee: Banner of the Hill

    python -m examples.melee
    python -m examples.melee --replay

Eight distinct D&D-inspired classes fight for a ruined hilltop watchtower.
The scenario uses simultaneous action submission, damage and healing phases,
limited class powers, and an uncontested flag objective. See the [scenario
and recorded runthrough](examples/melee/README.md).

## Two-player battle: The Stone Crossing

    python -m examples.bridge
    python -m examples.bridge --replay delivery
    python -m examples.bridge --replay capture

Two bands of thirty fighters, each commanded by a human leader, contest a
bridge and two fords. Escort or capture a caravan using simultaneous squad
orders, morale, casualties and supply. See the [scenario and runthroughs](examples/bridge/README.md).

## Open-world epic: The Nine Shores

    python -m examples.nine_shores --presentation llm
    python -m examples.nine_shores --replay peacemaker --presentation symbolic

A mythological sandbox with nine regions, autonomous settlements, creatures,
seasonal scarcity, gifts, feuds, oaths and travelling songs. The hero's deeds
produce emergent histories rather than a fixed quest chain. See the [scenario
and three runthroughs](examples/nine_shores/README.md).

## Shared psychological brain: Psyche

    python -m examples.psyche --human hero
    python -m examples.psyche --human none --turns 30 --seed 7

Three characters share one PMR brain program with distinct personalities,
values, memories, beliefs, relationships, emotions and commitments. Humans
and autonomous selectors choose from the same admissible thoughts and deeds.
The world remains authoritative. See the [psychological sandbox](examples/psyche/README.md).

## Classic Hunt the Wumpus

    python -m examples.wumpus
    python -m examples.wumpus --seed 7

Gregory Yob's original cave game: 20 rooms on a dodecahedral graph, two
bottomless pits, two super-bat colonies, one Wumpus and five crooked arrows.
Move or shoot using the classic text prompts. A seed reproduces the initial
layout and subsequent random choices. The world and player brain use PMR
and positive Horn guards; the Python launcher constructs initial facts,
selects admissible transitions and prints only private observations.
No LLM or additional dependencies are required. The rules follow the
[original game listing](https://www.atariarchives.org/morebasicgames/showpage.php?page=178).

## PMR

Petrell uses a textual multiset-rewriting language: quoted JSON strings and
signed decimal integers are constants; identifiers in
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

The evaluator maintains the least fixed point for each snapshot, including
the initial one and every world wave. Unchanged dependency groups reuse their
closure and indexes; affected recursive groups use semi-naive evaluation. Removing the last supporting resource
automatically invalidates dependent conclusions; derived atoms never enter the
authoritative multiset. No separate retraction rules or persistence semantics
are required. The same optional Horn fragment is available to each brain.

API: closure(state, doc.clauses) returns only derived atoms;
infer(state, doc.rules, doc.clauses) enumerates instances; apply(state, *batch,
clauses=doc.clauses) rechecks all guards against the pre-state. Transition.lhs
contains only consumable atoms; Transition.guards contains derived tests.
Game.derived(component) exposes the local closure.

## Generic component networks

The underlying engine is now a bulk-synchronous network of independent
PMR + Datalog components. The game scheduler is a specialization, not part
of the communication semantics. No component needs to be named world.

    from petrell import Component, Network, Policy, parallel_policy, parse

    network = Network({
        "a": Component(parse('item(1). item(X) -> send("b","item",X).')),
        "b": Component(parse('recv("a","item",X) -> stored(X).'),
                       parallel_policy()),
    }, channels={("a", "b")})

    network.superstep()  # b receives the message
    network.superstep()  # b consumes the message

A component owns a document (initial multiset, Horn clauses and PMR rules)
and a default local selection policy. A plain Document may also be supplied;
it receives the default policy (first enabled transition, one wave).

Policy(select, budget) calls select(name, local_state_copy, enabled_options)
and accepts a transition, an iterable of compatible transitions, or None to
stop. The budget limits local waves, not the number of atoms or messages.
parallel_policy(budget=1, select=...) constructs maximal compatible batches.
Network.state, derived and options inspect committed local state only.

Each superstep stages local rewrites independently, extracts outgoing send
atoms after each rewrite batch, then publishes all local state changes and
routed messages together. The router maps send(destination, topic, ...) to
recv(source, topic, ...), assigning source from the sending component name.
Messages are unordered, multiplicity-preserving, and retained until consumed.
A self-message also waits for the barrier. No routing occurs during local
deliberation. This is exactly-once delivery in the in-memory abstract model,
not a distributed reliability or authentication protocol. Rules and selectors
are trusted; ordinary recv atoms can be introduced by trusted local rules.

Channels are directed name pairs. Omitted channels permit every pair,
including self; explicit channels restrict routing. An invalid message or
selection aborts the entire automatic superstep before committing any changes.
External side effects in Python selectors cannot be rolled back.

Use network.superstep(active=("a",), policies={"a": Policy(..., budget=3)})
to override policies or activate a subset. Inactive nodes still receive mail.
The returned mapping counts local waves; network.epoch counts committed
barriers. Nodes run in canonical name order in the current single-threaded
implementation. Identical local choices yield the same committed result
regardless of local execution order; shared external selector state can
introduce dependencies and must be avoided for that guarantee.

For explicit scheduling, phase = network.begin(active), followed by
phase.advance(name, policy), phase.commit() or phase.abort(). A phase can be
advanced repeatedly with no intermediate message delivery. Its state/options/
derived methods inspect staged local state; network inspection remains
committed. Unadvanced components perform the identity transformation. Only
one phase may be open. If a manually managed phase raises, the caller should
abort or deliberately continue it; automatic superstep handles abort itself.

Run the [three-component relay](examples/network/README.md):

    python -m examples.network

## Game specialization

Game constructs a Network with a star topology centered on the world. Game.options(component) reads
only the local state. Game.step validates local admissibility and routes any
produced send(destination, topic, ...) atoms, removing them from the sender
and adding recv(sender, topic, ...) to the recipient. The sender identity is
assigned by the router. In this compatibility wrapper, world-to-brain and brain-to-world routes are
allowed; brain-to-brain communication must go through the world. Generic
networks permit arbitrary directed topologies. Invalid routes fail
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
waves are exhausted, the API retains the staged world and unpublished responses and refuses a
new round until world_phase resumes and finishes. Game.state('world') exposes
this staged state for inspection; Game.network.state('world') exposes only
the last committed state. world_phase returns the
number of waves. Manual Game.step remains an immediate single-transition API
outside the synchronized scheduler.

The initial world phase runs before the first player turn. Semantic simultaneity
does not require threads: the hot-seat UI collects choices sequentially, but
earlier choices cannot affect later brains' local options within the round.

## Natural-language presentation

    python -m pip install -r requirements-llm.txt
    python -m petrell --presentation llm

The optional HTTPX presenter translates player-local states and legal menus
using an OpenAI-compatible model. Configure via environment variables or
conf.json; see [configuration, presentation modes and tests](docs/presentation.md).
The default remains symbolic and dependency-free.

## Benchmarks

    python -m benchmarks --repeat 3

See [whole-workload benchmarks and profiling results](benchmarks/README.md)
for game replays, dynamic routing and multi-component message workloads.

## Scope

Single-process, single-threaded proof of concept, in-memory only. No
networking, durable transactions, authentication, process isolation, general
planning or incremental Datalog maintenance. Private menus do not constitute a
security boundary; the host and game rules are trusted. Repeated rules can
accumulate facts or loop. Enumeration can grow combinatorially. Matching uses an explicit DFS stack
rather than Python recursion. Python API states require nonnegative integer
counts and valid ground atoms; program validation enforces the text term domain. The parser uses Python's
Unicode tables and character-based diagnostics. Rule options and printed multiplicities are materialized by the CLI.

The Horn evaluator compiles dependency groups and uses semi-naive fixed-point
iteration, cached relation supports and lazy argument indexes. Changed groups
recompute from scratch; full cross-snapshot incremental maintenance and a
cost-based join optimizer remain future work. Parallelism is semantic, not
multithreaded. See [optimization results](benchmarks/OPTIMIZATION.md).

## Categorical engine

The separate categorical backend uses libcat89 via an independent compiled
CFFI package. The legacy PMR engine does not import it. See
[the categorical guide](docs/categorical.md) for installation, the data-only
game format, inference and proof obligations.

    python -m pip install cffi  # first installation only
    make binding  # sibling libcat89 checkout, -O2 by default
    # or: make binding CAT89_SOURCE=/absolute/path/to/libcat89 OPT=-O3
    python -m petrell.categorical examples/categorical/treasure/game.json --verify --explore
    python -m petrell.categorical examples/categorical/wumpus/game.json
    python -m petrell.categorical examples/categorical/psyche/game.json --human none --order random --seed 7

The native binding pins an exact reconciled libcat89 main revision; see
[the binding instructions](bindings/cat89/README.md). Optional Z3, HiGHS and
OpenSpiel providers can be enabled independently.

### Ashford: emergent quests

See [the Ashford example](examples/categorical/ashford/README.md), a data-only adventure with
persistent promises, conditional quests and two checked runthroughs.

### Cynoscephalae: ancient battle

See [the categorical battle example](examples/categorical/cynoscephalae/README.md): terrain, formation cohesion, support, reserves and a declarative opponent with a checked runthrough.

### Crossroads, 1944: persistent command

See [the WWII-era command scenario](examples/categorical/ww2_crossroads/README.md): standing orders, independently acting formations, mission lifecycle, terrain and a checked campaign runthrough.

### Catalaunian Plains, 451

See [the balanced hex-map battle](examples/categorical/catalaunian_plains/README.md): 63 hexes, matched coalitions, weighted movement, persistent orders and fog of war.

### The Interregnum: living-world simulation

See [The Interregnum](examples/categorical/interregnum/README.md) for a
modular declarative medieval kingdom and headless simulation benchmark.
The current increment adds conserved-money market transactions and cargo
missions using dynamic, native family-indexed shortest routes to the living
resource economy. Phase 3 adds resource-mediated military formations, recruitment, wages,
combat, sieges and occupation. Phase 4 adds autonomous faction councils,
recognition, taxation, treaties, commissions and contested crown accession.
Phase 5 adds private mandates, reconnaissance, bounded last-known reports,
and uncertain military and market outcomes.

    make bench-interregnum SIZE=miniature DAYS=7
    make bench-interregnum SIZE=standard DAYS=30

For the native-mechanics migration plan and matched Interregnum
acceptance benchmark, see [native mechanics](docs/native-mechanics.md).

Ordinary outcome point writes now execute in libcat89. The original Python
implementation remains only as a differential-test oracle. Other mechanics
still use the existing evaluator.

Typed finite expression DAGs and dense Boolean quantifier reductions now
execute in libcat89 as well. Python retains observation scoping, sparse
quantifier planning, recursive closure orchestration and game scheduling.

Finite parameter enumeration, guard ordering, stable projected binding
deduplication and sparse equality-index probes now execute in libcat89.
Python still binds lexical scopes, extends row dictionaries, evaluates
residual guards and orchestrates predicate closure.

## LLM-declarative engine

The independent PMR-free runtime uses model-proposed actions and state patches,
structural validation and a durable journal. See [the declarative guide](docs/declarative.md).
The PMR Iliad scenario remains independent: see [its guide](examples/iliad/README.md).

## Regression tests

    python -m pip install pytest -r requirements-llm.txt
    make test-pmr
    # After make binding (install cffi and python-chess for native/chess tests):
    make test-all

Test suites run in separate processes to preserve existing test-module imports.
Symbolic presentation is forced for deterministic regression tests.
