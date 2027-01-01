# Proteus migration

The working branch keeps the current CLI and old suites intact during development.
The archive preserves the experimental engines and all history from main at the fork.

| Petrell reference | Recorded commit |
| --- | --- |
| main at fork | `682093cfaf5e74d954375095fa73e370d724e97e` |
| archive/multi-engine, from proteus-rosetta-engines ([PR #3](https://github.com/reitmaaj/petrell/pull/3)) | `d8abf19847b23595c0a39ee06e18fad52166ddb8` |
| rewriting-logic-engine | `13b6563c1d8053a8ccab11ac578efa56cd090f36` |
| computation-api | `390887ee92d487e256fd9407673c46d4a2f7d878` |
| proteus-nim | `4f98374041938a68aac78af829082f26409cf7a2` |

## Run the migration checks

Use Python 3.12 and a clean sibling checkout of the private reitmaaj/proteus repository.
The checkout supplies the parser seed and self-grammar as well as the Python modules.

```sh
git -C ../proteus checkout --detach "$(cat proteus.rev)"
make test-proteus
```

Set `PROTEUS_SOURCE` to override the checkout location. The dedicated suite fails
on missing dependencies, empty discovery or skipped cases. The original PMR suite
runs independently. The integration workflow checks the pin and needs the Actions
secret `PETRELL_RESEARCH_READ_TOKEN` with read access to Proteus contents.

At the fork the three main workflows passed. The [previous integration job](https://github.com/reitmaaj/petrell/actions/runs/49648490204/job/152914428220)
stopped at its credential check. The [parser run](https://github.com/reitmaaj/proteus/actions/runs/52848549215)
reported failure without step results. Require a clean integration run before promotion.

## Native reference tests

The runtime and tests derive from the recorded PR #3 revision. The finite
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
the listed modules participate. The native reader rebuilds the grammar
reader from its seed and self-description, links the supplied modules and
checks the parse against the original scenario bytes. Invalid input stops
preparation. No other parser retries the scenario.

The translator receives a tree of `[label, parts]` nodes. Each part is
`["char", scalar]` or `["child", node]` in source order. The transport
converts code-point lists to string atoms without assigning rule meanings.
Use trusted packages and snapshots. This in-process adapter provides no sandbox.
