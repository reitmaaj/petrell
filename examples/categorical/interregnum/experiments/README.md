# Phase 6A–B: experimental instrumentation

This package is an offline, trusted observer of phase 5. It does not
introduce a scenario phase, a game rule, a new runtime mechanism or a
presentation path. Run ordinary phase-5 benchmarks separately for engine
performance. The observer never supplies a decision, consumes the
simulation RNG or alters a snapshot.

## Run and inspect

From the repository root:

    make test-categorical
    python -m examples.categorical.interregnum.experiments.runner --size miniature --days 90 --world-seed 7 --seed 7 --output build/interregnum/experiments/check
    make experiment-interregnum SUITE=smoke JOBS=2
    make report-interregnum SUITE=smoke

The single-case check should reproduce the verified phase-5 miniature
90-day digest:

    efffdc8e56dbc7a484a9441ba86b63b8e889d8b60a8713b8ecaa745f6d0f7c4d

The exact digest also depends on the phase-5 specification's declaration
order and the runtime version. The saved world retains insertion order.
The regression suite compares instrumented and ordinary execution directly
and independently reconstructs final state ordinals from the journal.

The single-case runner accepts --size, --days, --world-seed, --seed,
--failed-harvest and --closed-road. The latter two repeat. For arbitrary
initial-state changes use a suite variant. When --suite is supplied, its
axes and variants define the cases; the single-case flags do not apply.
--rounds limits activations. An exhausted budget publishes a marked
unfinished result and returns status 2. A failed accounting assertion or
other exception exits nonzero and does not publish that case. Existing
case directories are not overwritten. Choose a new output directory to
repeat a suite or use another runtime revision. --dry-run expands and
prints the selected cases without simulating.

Full accounting and the exact event journal are enabled by default.
--no-events omits the journal; --no-audit skips the expensive independent
per-transition oracle (engine invariants still apply). Python -O is
rejected when auditing. Both options retain daily and lifecycle output.
For a first large longitudinal sweep, omit the event journal if disk
space matters. Run expensive full audits on smoke and representative
cases before switching to no-audit. Use process parallelism according to
available memory; each worker constructs its own game and native objects.

## Outputs

Each case gets an immutable, hash-named directory under the selected
output directory. These files contain **omniscient private world data**;
never send them to the player-facing presenter.

| File | Meaning |
|---|---|
| world.json | Exact monolithic specification, including interventions |
| daily.jsonl | Initial day 0, each completed day, optional partial final sample |
| events.jsonl | Every command, arguments, actual outcome, visibility and decoded state deltas |
| lifecycles.jsonl | One terminal or right-censored record per episode |
| summary.json | Seeds, version, specification hash, final digest, simulation metrics, audit count and diagnostics |

A daily record labelled day N describes the state after N completed days,
with interval flows since the previous sample. Day 0 has no flows.
A budget cutoff within a day adds a partial sample; no flow is counted
twice. Daily data includes individual towns, companies, councils,
merchants and non-unknown reports, stock including cargo, money and Gini,
population, hunger, control/recognition, sovereignty, treaties, road
closures and report accuracy. Flows include production, consumption,
curtailment, deaths, desertion, tax, military patronage and trade.
Trade profit counts realized sale proceeds minus recorded cargo purchase
cost, not the value of unsold cargo. Wealth inequality includes all
agents, even calendar and institutional agents with zero balance.

Journal deltas are ordered by stored field and mixed-radix cell index.
Each entry records [field, arguments, old value, new value]. Replaying
the deltas in revision order from the saved specification reconstructs
the committed final state without resampling any randomness. This does
not independently prove that the declared transition was admissible;
the ordinary authoritative engine and independent oracle check that.

The accounting oracle checks actual per-agent resources, civilian and
military population, production, consumption, currency transfers, ballots
and treaties, and is shared with the existing regression suite. It
does not call the engine's expression evaluator. It does not independently
reimplement every policy, guard or stochastic outcome.

## Episodes and diagnostics

Separate episode identities distinguish trade (seek/delivery), recon,
commission, campaign, mandate, council objective, endorsement, disputed
recognition, peace offer and sovereign tenure. Starts follow actual
changes in the relevant state. Initial active states are marked initial.
Stages and target changes preserve revision and date. Trade retargeting
includes the normal transition from sourcing to delivering; the exact
redirect_cargo count remains available separately. Campaign fulfilment
means the target came under the company's faction's control, not proof
that this company caused it. Recognition dispute resolution can occur by
recognition or by a change of controller; consult the closing reason.
A commission offer and acceptance belong to the same episode. Explicit
defaults, cancellations, releases and successful outcomes remain distinct.
A horizon or activation-budget cutoff yields unresolved episodes, not
failures. A changed mandate, goal or endorsement ends a tenure as
superseded, not a failed mission.

Charges use actual actor activations, grain consumed, net balance
increases/decreases and action counts. They can overlap across distinct
episode kinds; do not sum them as a global resource ledger. Charges are
net actor balance changes on its own activations, not every payment by
another agent. Daily flows and the accounting oracle supply the global
ledger. Sovereign tenure belongs to the office, not a particular agent.

The diagnostics include population minima, hunger peaks, cumulative
flows, per-role actions, individual idle streaks, goal/mandate/endorsement
and market-policy changes, and A→B→A reversals within 14 days. They also
summarize episode durations, resource charges, and whether a commission
offer had a recent target report available. Report availability does not
prove causal use. Camping may be prudent; repeated changes may be
adaptive. These indicators identify candidates for inspecting the exact
history, not automatic measures of narrative quality.

## Suites and matched comparisons

| Suite | Runs | Purpose |
|---|---:|---|
| smoke | 12 | All sizes, 7 days, three engine seeds |
| baseline | 32 | Miniature 90-day factorial world/engine seeds |
| longitudinal | 48 | Miniature and standard, 360 days |
| scaling | 12 | Standard/large 360 days, stress 30 days |
| perturbations | 80 | Miniature 90 days, paired initial interventions |
| holdout | 16 | Miniature/standard 360 days, reserved independent seeds |

    make experiment-interregnum SUITE=baseline JOBS=4 EXPERIMENT_FLAGS=--no-events
    make experiment-interregnum SUITE=perturbations JOBS=4 EXPERIMENT_FLAGS=--no-events
    make report-interregnum SUITE=perturbations

The existing generator caps horizons at 360 days. Multi-year simulation
is deferred; changing the calendar and finite-domain budget would
change the experimental baseline.

Suite JSON has a groups array. Each group specifies nonempty arrays
sizes, days, world_seeds, seeds and variants. A variant contains name
and optionally failed_harvests, closed_roads and initial_overrides.
Each override addresses a mutable field with field, args and value.
An unmodified baseline named baseline permits paired comparison.
The runner hashes the entire case, stores the actual specification hash
and records Git revision and dirty status. The engine seed controls both
choice tie-breaking and outcome randomness; it is independent of the
world seed, not split into separate choice/outcome RNG streams.

The bundled interventions change local crop fertility, initial crown
cash, reciprocal peace or recognition. Initial cash depletion deliberately
changes the initial money endowment; subsequent transitions still
conserve that endowment. The report computes medians, minima and maxima
by size, horizon, variant and instrumentation mode, and matched
intervention-minus-baseline deltas at the same world and engine seed.
Incomplete and unmatched cases are listed rather than silently pooled.
Do not mix runtime revisions or variant definitions in a report.
A common engine seed does not align individual random draws after
divergent decisions. These are paired initial-state experiments, not
historical branch interventions or estimates of individual transition
effects. No policy calibration or claimed causal inference occurs yet.

The simulation report's cpu_s and elapsed_s include observer work.
callback_cpu_s and callback_elapsed_s separately measure the synchronous
callback; subtraction is an approximate accounting of the engine time
inside that instrumented run, not a substitute for an uninstrumented
benchmark. Disk IO, initial compilation, initial/final sampling and
native peak RSS require separate measurement when comparing performance.

## Phase-six sustainability experiments

The existing suites and default phase remain phase 5. A single run
accepts --phase 6 and --geography shuffled. Suite variants may specify
phase (5 or 6), geography (legacy or shuffled) and compare_to (the
name of the matching unperturbed variant). Both settings form part of
case identity when supplied. World generation, audit and runtime
metadata remain independent.

| Suite | Runs | Comparison |
|---|---:|---|
| sustainability | 24 | Miniature 90-day phase 5 vs 6; phase-6 peace and famine vs phase-6 control |
| sustainability_longitudinal | 16 | Miniature and standard 360-day phase 5 vs 6 |
| diversity | 24 | Four independently shuffled miniature worlds, three engine seeds, phases 5 and 6 |
| sustainability_holdout | 16 | Shuffled independent held-out miniature/standard annual worlds; reserve for final evaluation |

    make experiment-interregnum SUITE=sustainability JOBS=4 EXPERIMENT_FLAGS=--no-events
    make report-interregnum SUITE=sustainability
    make experiment-interregnum SUITE=sustainability_longitudinal JOBS=4 EXPERIMENT_FLAGS="--no-audit --no-events"
    make report-interregnum SUITE=sustainability_longitudinal
    make experiment-interregnum SUITE=diversity JOBS=4 EXPERIMENT_FLAGS=--no-events
    make report-interregnum SUITE=diversity

Run matched controls in the same Git revision; do not combine existing
phase-5 result directories from another revision. For new reports, the
number of distinct specifications, initial/final states and
specification/engine-seed pairs exposes exact duplicate geographies.
Identical final states alone do not prove identical histories.
Nominal n is retained rather than pretending duplicate initial worlds
are independent geographic samples.

The phase-6 population denominator includes displaced groups.
Daily records and cumulative flows distinguish resident deaths,
displaced deaths, rations, resettlement and military mobilization.
A same-cargo reversal requires consecutive actual redirect_cargo
actions with an A-B-A target sequence within fourteen days, without
an intervening successful purchase or sale. Earlier summaries lacking
this metric do not acquire a fabricated zero. Retain the old broad
market-goal reversal counter for comparison.
