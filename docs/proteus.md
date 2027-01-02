# Proteus packages and gameplay

See the [archive guide](archive.md) for the earlier runtimes and recorded revisions.

## Run the checks

Use Python 3.12 and the private Proteus checkout described in the
[setup instructions](../README.md#play). Include the parser seed and
self-grammar under `examples/modular_parsing` in the checkout.

```sh
make test
```

The pinned integration workflow checks `proteus.rev` and runs the required
tests and both launchers. Configure the Actions secret
`PETRELL_RESEARCH_READ_TOKEN` with read access to Proteus contents.
A separate weekly compatibility workflow checks the tip of
`research/protean-parsing` for drift. Its result has no effect on the
pinned check. Upstream compiler and proof checks run separately.

## Native reference tests

The runtime and tests derive from [PR #3](https://github.com/reitmaaj/petrell/pull/3). The finite
handover check lives under tests only. Native Nim and its route manifests
live under `tests/fixtures/native-nim/`. Run a scripted reference game with

```sh
PYTHONPATH=../proteus python3 -m petrell.proteus tests/fixtures/native-nim/game.proteus --moves 2 2 1
```

The fixture `tests/fixtures/petrell-behavior-0.2.json` records observations from
the original native Nim and PMR treasure games. The tests compare the observed
game graphs with these fixed expectations. Runtime code never loads the fixture.

## Configured controllers

A native T controller accepts a binary pair `(configuration, request)`.
`prepare_controller(source_text, configuration)` binds that first input with
Proteus S. Pass its result to `Engine`. The executor applies any requested
checked TM or TL translation after specialization. By default it sends
`init`, `turn`, `observe`, `decisions` and `advance` requests.
The configuration accepts strings and proper lists. Different configurations
produce distinct snapshot identities.

## Author a game

The [Nim manifest](../examples/proteus/nim/game.json) selects a shared
definition. Petrell resolves `scenario` under the game directory and
`formalism` under the host's formalism root.

```json
{"formalism": "transitions", "scenario": "game.rules"}
```

[The whole game](../examples/proteus/nim/game.rules) consists of four lines.

```text
initial (white, black, 5)
(P, Q, N) -- P:K --> (Q, P, N-K) where K in [1, 2], K <= N
winner (P, Q, 0) = Q
view (P, Q, N) = [P, repeat(t, N), winner]
```

Run it from the repository root with the pinned Proteus checkout.

```sh
PYTHONPATH=../proteus python3 -m petrell.loader examples/proteus/nim/game.json --moves 2 2 1
```

White takes the last token. The last line of the program preserves the
original public observation `["black", [], "white"]`. Black occupies
the first slot but nobody can move. Omit `--moves` for interactive play.

Try one change at a time in the rules file.

- Change `[1, 2]` to `[1]`. Only one-token moves remain. Try `--moves 1 1 1 1 1`.
- Change `= Q` to `= P` on the winner line. All moves remain legal as before,
  but Black now wins after `2 2 1`.
- Change `(Q, P, N-K)` to `(P, Q, N-K)`. White keeps the turn.
- Delete the view line to inspect the default public projection.

[Hold](../examples/proteus/hold/game.rules) uses exactly the same definition.
Run it with `examples/proteus/hold/game.json --moves hold finish`. Red
moves twice and wins. With `--moves pass`, Blue wins without acting.

### The transitions language

Keep one declaration per line, including a final newline. The current
[grammar](../formalisms/transitions/Rules.mg) uses the spaces shown above.
Use an initial tuple, one or more transitions, one or more winner clauses
and an optional public view, in that order.

- Lowercase names denote atoms. Uppercase names bind variables local to a
  clause. Natural numbers use decimal digits without leading zeros.
  The initial tuple fixes the width and the sort of each field.
- In `(P, Q, N) -- P:K --> (Q, P, N-K)`, the left tuple matches the
  current state. Constants and repeated variables constrain the match.
  The label gives the actor and decision ID. The right tuple gives the
  entire successor. Only successor fields support subtraction.
- A `where` list introduces finite domains and natural-number comparisons.
  Each `in` binds a fresh variable to distinct literals of one sort. A
  comparison can use earlier bindings. Rules and the Cartesian product of
  domains follow source order. Guards filter candidates before evaluating
  successors. Underflow in a surviving candidate signals a model error.
- Actors and winners use atoms. Decision IDs use atoms, numeric literals
  or enumerated numbers. The translator preserves the spelling of numeric
  choices. Computed numeric state fields cannot serve directly as IDs.
- Live positions require a single actor, distinct IDs and no winner.
  Terminal positions require no moves and exactly one matching winner.
  The evaluator checks the initial position and each proposed successor.
  A dead end without a winner, conflicting rules or a nonmatching view
  prevents publication. This local check permits cycles.
- The default observation contains the state tuple and the winner or
  an empty list. A view projects values, `winner` and `repeat(atom, count)`
  for both observers. Internally each natural uses a list of `"t"` markers,
  including an empty list for zero. This also applies to an unformatted
  numeric observation. Large literals and generator products can exhaust
  evaluation budgets. This first formalism targets small public games.

## Define another formalism

Create a directory under `formalisms/` with a
[descriptor](../formalisms/transitions/formalism.json), grammar modules
and two T artifacts. No host registration step applies. The Python API
accepts a trusted alternate directory through `load(path, formalism_root=...)`.
A formalism name selects one directory. Asset paths stay under that
directory, including after resolving symlinks.

1. Supply `grammars` in order, the exported `root`, `encoding` (`plain`
   or `canonical`), `tree`, `translator` and `controller`. The loader admits
   the grammar and checks the parse against the original bytes with
   independent replay. Invalid input stops preparation.
2. Write `artifact translate : T`. With `parts-v1` the translator receives
   `[label, parts]`. Parts contain `["char", scalar]` or `["child", node]` in
   order. With `leaf-text-v1` a third field carries the exact spelling of
   a childless node or nil for an interior node. The
   [transition translator](../formalisms/transitions/translate.proteus)
   checks sorts and bindings, resolves variable slots and returns
   `["ok", configuration]` or `["reject", diagnostic]`.
3. Write `artifact game : T`. The
   [shared evaluator](../formalisms/transitions/controller.proteus)
   derives the ordered relation of actor, decision and successor per
   position. It projects menus and checks actual advances independently
   from the same rules. A standalone definition reserves the reply
   `["!invalid", diagnostic]` on `init`, `turn` and `advance` for model
   errors. An illegal action returns `["reject"]`.

To prepare several sources with one definition, use the following code.

```python
from pathlib import Path
from petrell.loader import Formalism, Language, reader_service
from petrell.proteus import Engine

definition = Formalism.open("formalisms/transitions/formalism.json")
language = Language(definition, reader_service())
for name in ("hold", "nim"):
    raw = Path("examples/proteus", name, "game.rules").read_bytes()
    game = Engine(language.prepare(raw))
    print(name, game.turn(game.initialize()))
```

The original six-field package format remains supported. It
combines `scenario`, `grammars`, `root`, `encoding`, `translator` and
`controller` in one directory and preserves the original two-field tree
and controller replies. The previous configurable Nim package lives in
`tests/fixtures/configured-nim/`. Its snapshots differ from the new game’s
snapshots. Use trusted definitions, game packages and saves. The adapter
runs in process without isolation.

## Position summaries

A shared formalism can opt in with `"positions": "position-v1"` in
`formalism.json`. The game source and manifest need no changes.
The controller derives a summary for each new state. Petrell checks its
shape and uses it to answer turn and menu queries locally.

| Request | Successful reply |
| --- | --- |
| `["init-position"]` | `["ok", initial_state, summary]` |
| `["position", state]` | `summary` |
| `["observe-position", state, payload, actor]` | The actor's observation |
| `["advance-position", state, payload, actor, decision]` | `["ok", successor, successor_summary]` |

A summary takes the form `["position", actor, ids, payload]`. A live
position supplies one nonempty actor name and a nonempty ordered list of
distinct decision IDs. A terminal position supplies nil and an empty list.
Petrell checks the actor and menu before advancing. The trusted controller
owns the opaque payload and must check the move and validate its successor.
The transition formalism retains the state and its checked rows in the
payload and rejects a mismatch with the supplied state.

An advance can return `["reject"]` or suspend for a capability. The final
`resume` follows the same reply format as the advance. These operations
and all four position requests reserve `["!invalid", diagnostic]` for model
errors. A rejected or malformed reply cannot commit a successor.

Each engine retains one summary keyed by immutable state object identity.
Switching between sessions can evict it. A cache miss or a restore asks
the controller for a fresh summary. Saves contain only the original state
and snapshot envelope. Changing the protocol or controller changes snapshot
identity, so saves from the previous transition controller cannot load
under this one. Execution limits apply per invocation, including the work
to summarize a successor in the same call as the advance.

## Preparation and saves

Loading a package reuses the admitted grammar in the same process. The
bootstrap key includes the pin, running checkout fingerprint, seed bytes,
self-grammar and preparation limit. A second cache keys links by that
reader, the ordered module bytes, entry and encoding. Both caches use LRU
eviction. A scenario edit runs the reader, translator and specializer again.

Linux also caches successful admissions across processes by default.
The loader selects a location on each load, in priority order.

1. If set, `PETRELL_ARTIFACT_CACHE` names the exact directory. An empty
   value disables disk caching. Relative overrides use the working directory.
2. An absolute `XDG_CACHE_HOME` selects `$XDG_CACHE_HOME/petrell`.
3. If `XDG_CACHE_HOME` is missing, empty or relative, Petrell uses
   `$HOME/.cache/petrell`. Without an absolute home path it falls back
   to memory alone. Other platforms use only the in-process caches.

Petrell creates missing directories with mode `0700` and leaves existing
permissions unchanged. Use a private directory controlled by the account
running Petrell. Treat entries as trusted compiler output. The loader
checks ownership, permissions, the key, payload checksum and native tree
format. If storage is unavailable or validation fails, normal admission
runs. Deleting the entries simply forces a rebuild on the next cold load.

`make bench` reports stages for the first load after imports. Run it twice
with the same directory to measure reuse in a fresh process. For a run
without disk caching, use `PETRELL_ARTIFACT_CACHE='' make bench`. Each
run also measures warm loads in-process.

Play runs only the prepared controller. Use `preparation_limit` for each
preparation invocation, `limit` for each native gameplay invocation and
`max_calls` for the external calls allowed per advance.

Snapshots travel as trusted JSON. The protocol and engine identity bind
the scenario, language, controller, execution route, gameplay limits and
named capability versions. Use a new version when changing a capability.
An incompatible snapshot fails before the controller receives the state.
The identity check provides compatibility, with no tamper protection.

The Nim benchmark measures source replay, translation, specialization
and 60 committed choices using the shared evaluator. It checks the
scripted result on each run. The older configurable game supplies
the comparison workload in `tests/fixtures/configured-nim/`. Run
`PYTHONPATH=../proteus python3 -m tools.bench_proteus --legacy` with
a separate cache directory to time that workload.

To compare the same declarative Nim game across the protocol change, run
the following from the Petrell checkout with the pinned Proteus available.

```sh
git worktree add --detach ../petrell-before b5a24f4db79d52f29f7704614f5fdec70a218df0
PYTHONPATH=../proteus python3 -S -m tools.bench_positions \
  --baseline ../petrell-before --games 60 --checked-games 4 > positions.json
```

The benchmark alternates versions and plays `2 2 1` with and without
turn, observation and menu queries before each move. It reports startup
of each prepared session, per-move times and whole sessions including
initialization. Separate untimed runs count controller calls and native
T evaluation steps. Omit `--checked-games` to measure only T.

## Simultaneous decisions

Wrap each controller in `proteus_port` and give `Network` a map of component
names to ports and explicit directed (sender, recipient, topic) channels.
Components with active turns participate together. If any automatic component
has a turn, the automatic group acts first, in a separate step.

`Session.collect` calls the selector with one name, actor, local observation
and menu at a time. Return an offered decision, `DEFER` to leave a player
out of the action batch, or `None` to cancel collection.
Deferred participants still receive messages. EOF and interruption also cancel.
The lower-level `advance` rejects missing or extra submissions.

The host stages each action against the prior committed state. Proteus
`emit` returns a list of [recipient, topic, payload] triples. The router adds
sender identities and calls each recipient's `receive` once with its ordered
inbox. No newly delivered message enables an action in the same step. A
failed action, disallowed channel, exhausted budget or rejected inbox leaves
the previous barrier intact. Use pure trusted callbacks since publication
cannot reverse external effects. These local views provide no process isolation.

## Treasure race

The [game rules](../examples/proteus/treasure/game.rules) use the
[protocol language](protocols.md). One shared seeker role supplies both
players. An automatic vault role announces the offer, buffers whole batches
of claims and sends each claimant a private reply. Use
`petrell.loader.load_network` to load a network manifest. The bundled
launcher keeps the existing one-argument selector API.

`petrell.treasure.start(net)` runs the forced announcement. The initial
player views now contain an offer. Call `play_round(net, state, choose, resolve)`
to collect the active players' choices and finish pending world work before
checking for termination. A claim produces a private reply. Acknowledgment
takes another player turn. Declining consumes the offer permanently.
Deferring keeps the offer or pending reply available.

Only a simultaneous pair of fresh claims calls `resolve(menu)`. Record the
returned ID with the two submissions to replay a tie exactly. Forced outcomes
consume no random draws. To save a settled game, serialize
`net.snapshot(state)` to JSON and load it with `net.restore(saved)`. Treat
the snapshot as private because it contains every component's state.

The regression suite compares 30 reachable states and 64 individual
transitions with the previous three-package implementation. It also checks
20 settled states and 54 round transitions against
the original PMR game in both collection orders. Coverage includes private views,
both tie outcomes, 15 all-defer loops and five terminal states. The fixture
describes the bundled race at round boundaries. Internal step counts can
differ between implementations.
