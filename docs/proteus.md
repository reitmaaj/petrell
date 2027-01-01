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
