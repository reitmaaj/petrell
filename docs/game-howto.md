# HOWTO: Create a Petrell game

A game consists of an authoritative world, one independent brain per player,
and rules describing how their states change. Start with two text files. No
Python code, LLM or game-specific interface is required.

## 1. Design the game

Before writing rules, decide:

- What resources and relationships constitute the world state?
- What can each player observe, and what remains private?
- Which requests can a player make from their local observations?
- How does the world resolve competing or invalid requests?
- How does the game terminate?

This tutorial implements **The Lost Lantern**. Alice and Bob start at a camp.
Both can walk to a ruin containing a unique lantern. The first successful
claim wins the lantern; the other adventurer receives a failure report.
Both acknowledge their results and the game stops. The world owns the
lantern and decides the winner. A brain cannot award itself the lantern.

Create a directory from the repository root:

```sh
mkdir -p examples/lantern
```

## 2. Know the language

A fact is a ground atom with a terminating period:

```prolog
at("alice", "camp").
lantern("ruin").
coin("alice").
coin("alice").
```

Each occurrence denotes a resource. There are two coins in this example.
Predicate names and variables are identifiers. Terms are quoted JSON strings,
signed decimal integers or variables. Any unquoted identifier in a term
position denotes a variable, regardless of capitalization. Parentheses are
required even for atoms with no arguments, such as `ready()`.

A parameterized multiset rewrite consumes its left-hand side and produces its
right-hand side, after matching variables:

```prolog
coin(P), coin(P) -> sword(P).
```

The example requires two coins belonging to the same player. To retain an
ordinary resource while using it, reproduce it on the right:

```prolog
key(P), locked("gate") -> key(P), unlocked("gate").
```

That key still counts as a consumed resource during batch selection. For a
nonconsuming test, define a positive Datalog relation:

```prolog
has_key(P) :- key(P).
locked("gate"), has_key(P) -> unlocked("gate").
```

A predicate signature (name plus arity) defined in a Horn clause head denotes
a derived relation. Derived relations observe the support of the multiset
as a set, and can appear on rewrite left sides as shared guards. They must
not appear as initial facts or rewrite outputs. Horn clauses recompute to
their least fixed point and lose conclusions when their last support
disappears.

Rules may have empty sides, e.g. `token() -> .` consumes a token. A rule with
an empty left side is always enabled; avoid one in the world unless you
deliberately want potentially unbounded execution. All variables in rewrite
outputs must occur on the left; all Horn head variables must occur in the
body. No comments, negation, arithmetic, function terms or fresh-variable
generation are supported. Use explicit facts and finite lookup tables
instead.

## 3. Define the authoritative world

Save this complete file as `examples/lantern/world.pmr`:

```prolog
start("alice").
start("bob").
at("alice", "camp").
at("bob", "camp").
path("camp", "ruin").
lantern("ruin").

walkable(X,Y) :- path(X,Y).
taken() :- claimed(P).

start(P), at(P,L) -> at(P,L), send(P,"view",L).

recv(P,"move",D), at(P,L), walkable(L,D)
    -> at(P,D), send(P,"view",D).

recv(P,"take"), at(P,"ruin"), lantern("ruin")
    -> at(P,"ruin"), claimed(P), send(P,"won").

recv(P,"take"), at(P,"ruin"), taken()
    -> at(P,"ruin"), send(P,"lost").
```

The two initial `start` tokens cause exactly one observation to be sent to
each player. The movement rule checks the player's actual location and the
world's actual map. The path is deliberately one-way to keep this first game
small.

The unique lantern is an ordinary consumable resource. Consequently only one
claim can succeed even when both players request it during the same round.
The successful claim produces `claimed(P)`; the derived `taken()` guard
then enables the other player's failure rule in a later world wave.

Do not put the winner into a separate Python variable or have the LLM decide
who wins. The world state already records the authoritative result.

## 4. Define the player brain

Save as `examples/lantern/brain.pmr`:

```prolog
known_path("camp", "ruin").

can_walk(X,Y) :- known_path(X,Y).

recv("world","view",L), can_walk(L,D)
    -> send("world","move",D).

recv("world","view","ruin")
    -> send("world","take").

recv("world","won") -> game_over("won").
recv("world","lost") -> game_over("lost").
```

The CLI instantiates this document independently for both players. Their
local states do not share facts. A brain knows the public path and receives
its own location; it does not read the world's `at`, `lantern` or
`claimed` predicates directly.

Each decision consumes its current observation and sends one request. A new
observation from the world enables the next decision. Once a result arrives,
the player acknowledges it by choosing the corresponding final rewrite.
Neither terminal fact enables further rules.

For distinct starting abilities or private information, use separate
brain documents with the Python Game API (section 8).

### Message semantics

The router transforms:

```prolog
send("world","move","ruin")
```

into the following fact in the world's state, when emitted by Alice:

```prolog
recv("alice","move","ruin").
```

The first argument changes from destination to actual sending component.
The topic and payload are preserved. Messages retain their multiplicities,
arrive only at a communication barrier and remain until consumed. In a
Game, brains communicate with the world; communication with other brains
must go through the world. The world and brains may use different rules
and different vocabularies.

## 5. Run, format and replay

From the repository root:

```sh
python -m petrell --format examples/lantern/world.pmr
python -m petrell --format examples/lantern/brain.pmr

python -m petrell \
    --world examples/lantern/world.pmr \
    --brain examples/lantern/brain.pmr \
    --players alice bob \
    --presentation symbolic
```

The formatter also checks syntax and document constraints. It prints
canonical text to stdout; it does not edit the file.

In this game every nonempty menu contains exactly one option. Enter `1`
for each player to move, then `1` for each to request the lantern, then
`1` for each to acknowledge their result. The terminal state contains
one winner and one loser. The full sequence can also be replayed:

```sh
printf '1\n1\n1\n1\n1\n1\n' | python -m petrell \
    --world examples/lantern/world.pmr \
    --brain examples/lantern/brain.pmr \
    --players alice bob --seed 0 --presentation symbolic
```

A seed controls the CLI's world arbitration choices. Do not assume a
particular winner independently of the seed and rule ordering. Recorded
numbered menus may change when you edit the scenario, so keep replays
under regression tests.

The standard UI's `0` means pass or stop further private rewrites during
this scheduler round; it does not emit a game-defined wait request. To
implement a physical wait in a synchronized scenario, define a legal
wait transition and a corresponding world rule. `q` quits and aborts
the currently staged brain round, leaving earlier commits intact.

## 6. Understand the scheduler

The standard game scheduler runs an initial world phase before prompting
players. Then it repeats the following cycle:

```text
Committed world observations
            |
            v
   Independent player decisions
   Alice brain      Bob brain
            |
      Brain barrier
            |
            v
   World resolves compatible batches
      wave 1 -> wave 2 -> ...
            |
      World barrier at quiescence
            |
            v
       New observations
```

With the default brain budget of one, each player selects at most one
local transition per scheduler round. `--brain-budget N` permits up to
N local rewrite waves per brain before the barrier. A player does not
see another player's staged choices or receive new messages during
that deliberation.

The world executes greedy maximal batches of distinct compatible ground
instances. Every consuming atom must fit the combined pre-wave multiset.
All derived guards observe the same pre-wave snapshot. Effects from one
wave may enable a later wave, not a transition in that same wave. Derived
guards do not reserve resources, but ordinary facts do, even if reproduced
on the right-hand side.

Use explicit stage tokens for mechanics requiring a precise resolution order,
such as simultaneous movement, damage, healing, and victory checks. A
world phase that never reaches quiescence stops at `--world-budget`
(default 100 waves) with a diagnostic; increasing the budget does not fix a
nonterminating rule. The API can resume a suspended world phase.

## 7. Optional natural-language presentation

Save as `examples/lantern/presentation.txt`:

```text
Alice and Bob are adventurers looking for a lost lantern in an ancient ruin.
A view reports the adventurer's own current location.
A move request proposes a journey; a take request proposes a claim.
Do not declare a claim successful until a won observation arrives.
A lost observation means the other adventurer secured the lantern first.
Use concise atmospheric language. Preserve exact legal actions and results.
```

The presentation context describes the scenario, not new game rules. Do not
put hidden facts, passwords or undiscovered solutions in shared context.

Once the optional HTTPX dependency and LLM endpoint are configured:

```sh
python -m petrell \
    --world examples/lantern/world.pmr \
    --brain examples/lantern/brain.pmr \
    --presentation llm --conf ./conf.json
```

The presenter automatically loads `presentation.txt` next to the world
document. `--context PATH` overrides that location. It receives player-local
state and legal transitions, and translates their descriptions without
changing the available choices. Press `s` to see the exact symbolic menu.
Use `--presentation-mode round` for less repetitive state narration, or
`decision` for staged decision states. Trace mode can additionally narrate
committed local rewrite waves. `--spectator` explicitly includes world
information; do not enable it for private player displays.

See [presentation configuration and tests](presentation.md) for DeepSeek
and other OpenAI-compatible endpoints, environment variables, configuration
file settings and fallback behavior. The symbolic game works offline.

## 8. Test the rules independently of the interface

Use the Python API for automated play and assertions. The following example
can be saved as a test or executed from the repository root. It tests the
actual PMR documents rather than reimplementing the game mechanics.

```python
from pathlib import Path
from random import Random

from petrell import Atom, Game, parse

root = Path("examples/lantern")
world = parse((root / "world.pmr").read_text(encoding="utf-8"))
brain = parse((root / "brain.pmr").read_text(encoding="utf-8"))

for seed in range(10):
    game = Game(world, {"alice": brain, "bob": brain})
    rng = Random(seed)

    def choose(player, state, options):
        assert len(options) == 1
        return options[0]

    game.world_phase(100, rng.choice)
    for _ in range(3):
        game.round(choose, select_world=rng.choice)

    state = game.state("world")
    assert state[Atom("lantern", ("ruin",))] == 0
    assert sum(state[Atom("claimed", (p,))]
               for p in game.players) == 1
    assert sum(game.state(p)[Atom("game_over", ("won",))]
               for p in game.players) == 1
    assert sum(game.state(p)[Atom("game_over", ("lost",))]
               for p in game.players) == 1
    assert not game.options("world")
    assert not any(game.options(p) for p in game.players)
```

For more substantial games, add tests for contested resources, stale
observations, invalid requests, alternative winners, failed actions,
budget exhaustion, termination and conservation invariants. Test across
several arbitration seeds. For small finite games, an independently written
reference model is particularly useful. Use a mock server when testing
LLM integration, so the results do not depend on network availability,
model behavior or paid API calls.

The same API allows distinct documents for each brain:

```python
game = Game(world, {
    "alice": parse(alice_source),
    "bob": parse(bob_source),
})
```

Here `alice_source` and `bob_source` denote your respective PMR document
strings. The stock CLI loads one shared brain document independently for
all named players; custom brain documents need a small Python launcher.

## 9. Patterns for larger games

| Requirement | Design pattern |
| --- | --- |
| A reusable map or class table | Store base facts and derive nonconsuming views with Horn clauses. |
| A unique item or limited supply | Use multiset resources and consume them atomically. |
| Private knowledge | Send only the observations a particular brain is entitled to receive. |
| A reusable turn permission | Consume an observation or turn token and issue its replacement after resolution. |
| Contested territory or occupancy | Derive control from unit positions and explicit conditions. |
| Absence, closed doors or destroyed units | Represent complementary states explicitly; vanilla positive Horn clauses cannot test absence. |
| Health, damage or ammunition | Use finite integer lookup relations and consume/replace current resource facts. |
| Simultaneous multi-actor orders | Collect one intent per actor, then advance a stage token once all orders arrive. |
| Game over | Record an explicit result, notify players and ensure no further physical actions are enabled. |
| Uncertain or stale requests | Validate against the actual world and provide explicit failure rules that consume the request. |
| Round or actor counters | Use finite successor lookup tables; no built-in arithmetic. |

In particular, a brain's admissible request need not be a guaranteed valid
world action: observations can become stale, and another player's action
can change the outcome. Design a response path for every reachable request.
An unhandled message can remain in the world indefinitely, leaving the game
apparently quiescent or stuck. The tutorial assumes trusted brain rules
that submit only its two supported requests; it does not implement a general
malformed-message handler.

Avoid unconditional world self-loops such as `ready() -> ready().`. Also
avoid using mutable Python or an LLM to perform mechanics that ought to be
authoritative rewrite rules. A Python scenario builder may generate static
tables or repeated rule templates, and a launcher may organize menus, but
keep physical state evolution in PMR/Datalog.

## 10. Study the existing examples

- [Treasure race](../examples/world.pmr): minimal resource contention and
  private responses.
- [Ruined Observatory](../examples/observatory/README.md): private discoveries,
  inventory, locked doors, cooperation and competition.
- [Banner of the Hill](../examples/melee/README.md): eight players, class
  abilities, simultaneous damage and a territorial objective.
- [The Stone Crossing](../examples/bridge/README.md): 60 fighters, twelve
  squads, multiple orders per player, morale, supply, river crossings and
  caravan escort. Its static scenario builder and grouped menu launcher
  demonstrate how to scale the same basic engine.
- [Generic network](../examples/network/README.md): arbitrary communicating
  PMR components beyond the standard world/brain game topology.
