# Earlier engines and scenarios

[archive/multi-engine](https://github.com/reitmaaj/petrell/tree/archive/multi-engine)
preserves PMR and Datalog, the categorical engine and libcat89 bindings,
the LLM-declarative runtime, experimental Rosetta and the mixed-engine
examples. Open the archived revision alongside your current checkout.

```sh
git fetch origin archive/multi-engine
git worktree add --detach ../petrell-archive d8abf19847b23595c0a39ee06e18fad52166ddb8
cd ../petrell-archive
python3 -m petrell
python3 -m examples.nine_shores --replay peacemaker --presentation symbolic
python3 -m examples.psyche --human none --turns 30 --seed 7
```

For Interregnum, follow the archived
[binding instructions](https://github.com/reitmaaj/petrell/blob/d8abf19847b23595c0a39ee06e18fad52166ddb8/bindings/cat89/README.md)
before running `make bench-interregnum SIZE=miniature DAYS=7`.
The [archived README](https://github.com/reitmaaj/petrell/blob/d8abf19847b23595c0a39ee06e18fad52166ddb8/README.md)
lists the other launchers and dependencies.

Use the original engine, scenario and version for existing saves. The
Proteus host accepts its own snapshot format only. It also drops the old
PMR Python exports, scenario switches and categorical APIs. The new
treasure race preserves decisions and outcomes at round boundaries.
Replaying an old seed alone cannot reproduce PMR scheduling.

## Recorded revisions

| Petrell reference | Recorded commit |
| --- | --- |
| main at fork | `682093cfaf5e74d954375095fa73e370d724e97e` |
| archive/multi-engine, from proteus-rosetta-engines ([PR #3](https://github.com/reitmaaj/petrell/pull/3)) | `d8abf19847b23595c0a39ee06e18fad52166ddb8` |
| rewriting-logic-engine | `13b6563c1d8053a8ccab11ac578efa56cd090f36` |
| computation-api | `390887ee92d487e256fd9407673c46d4a2f7d878` |
| proteus-nim | `4f98374041938a68aac78af829082f26409cf7a2` |
