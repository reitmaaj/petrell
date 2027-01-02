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
checked TM or TL translation after specialization. It sends the resulting
controller ordinary `init`, `turn`, `observe`, `decisions` and `advance` requests.
The configuration accepts strings and proper lists. Different configurations
produce distinct snapshot identities.

## Grammar and scenario inputs

A trusted package directory contains a JSON manifest. Supply `scenario`,
`grammars` (an explicit list), `root`, `encoding` (`plain` or `canonical`),
`translator` and `controller`. All files use package-relative paths. Only
the listed modules participate. The loader builds or reuses the admitted
reader and linked grammar. Every load parses the original scenario bytes
and replays the parse against them. Invalid input stops
preparation. No other parser retries the scenario.

The translator receives a tree of `[label, parts]` nodes. Each part is
`["char", scalar]` or `["child", node]` in source order. The transport
converts code-point lists to string atoms without assigning rule meanings.
Use trusted packages and snapshots. This in-process adapter provides no sandbox.

## Play and edit Nim

From the repository root with the pinned Proteus checkout, run

```sh
PYTHONPATH=../proteus python3 -m petrell.loader examples/proteus/nim/game.json --moves 2 2 1
```

Omit `--moves` for interactive play. Cold startup rebuilds the reader and
links the grammar in T, which can take a minute or more. White takes the
last token in the scripted game. The initial scenario lives in
[`game.nim`](../examples/proteus/nim/game.nim).

```text
players white black
pile 5
take 1
take 2
```

Delete only the `take 2` line and play with `--moves 1 1 1 1 1`. The
opening menu now offers only `1`. Keep a line ending after each declaration.
This example accepts White and Black in either order, a starting pile of
1–9 tokens and distinct take amounts from 1–9. Include `take 1` so every
nonempty pile admits a move. Declaration order sets the menu order.
The player who takes the last token wins.

- [Game.mg](../examples/proteus/nim/Game.mg) declares the game and exports
  a move slot. [Take.mg](../examples/proteus/nim/Take.mg) fills that slot.
- [translate.proteus](../examples/proteus/nim/translate.proteus) checks player
  and move declarations and builds the configuration. The translator returns
  `["ok", configuration]` or `["reject", diagnostic]`. A new grammar rule
  needs an explicit interpretation here.
- [controller.proteus](../examples/proteus/nim/controller.proteus) computes
  legal actions and applies them. Both operations use the configured costs.
  The loader binds the configuration to the controller before play.

Use `petrell.loader.load(path)` for a single scenario. To try several
scenarios with the same grammar, construct `Language(Package.open(path), Reader())`
once. Pass original scenario bytes to `language.prepare` and the prepared result
to `Engine`. No parse or link occurs during moves. These interfaces remain
experimental.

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

Run `PYTHONPATH=../proteus python3 -m tools.bench_proteus` on Linux. A
Python 3.12.16 run on the five-token Nim package measured 45.825 s for
the first load, 394.52 ms median across five warm loads and 3.96 ms
median per committed decision across 60 moves. Peak process RSS reached
22,164 KiB. These measurements include the stock Python T interpreter.
This measurement predates persistent caching and reflects a cold load.

## Simultaneous decisions

Wrap each controller in `proteus_port` and give `Network` a map of component
names to ports and explicit directed (sender, recipient, topic) channels.
Components with active turns participate together. If any automatic component
has a turn, the automatic group acts first, in a separate step.

`Session.collect` calls the selector with one name, actor, local observation
and menu at a time. Return an offered decision, `DEFER` to leave a player
unchanged, or `None` to discard the batch. EOF and interruption also cancel.
The lower-level `advance` rejects missing or extra submissions.

The host stages each action against the prior committed state. Proteus
`emit` returns a list of [recipient, topic, payload] triples. The router adds
sender identities and calls each recipient's `receive` once with its ordered
inbox. No newly delivered message enables an action in the same step. A
failed action, disallowed channel, exhausted budget or rejected inbox leaves
the previous barrier intact. Use pure trusted callbacks since publication
cannot reverse external effects. These local views provide no process isolation.

## Treasure race

The three [packages](../examples/proteus/treasure/) share a grammar and a
translator. Each scenario binds a role to the player or world controller
through the same loader as Nim. The Python host wires the directed channels
and schedules a world step after each batch that needs one.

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

The regression suite compares 20 settled states and 54 transitions with
the original PMR game in both collection orders. It checks private views,
both tie outcomes, 15 all-defer loops and five terminal states. The fixture
describes the bundled race at round boundaries. Internal step counts can
differ between implementations.
