# Native mechanics migration

## Responsibility boundary

Petrell hosts a declarative simulation. Networking, input, presentation
(including LLM narration), configuration and persistence adapters live in
Python. All decisions that change simulation semantics must ultimately
come from libcat89: type checking, interpretation, state transitions,
admission, scheduling, visibility, random choices, strategy and verification.
No game-specific vocabulary belongs in libcat89.

The existing Python categorical evaluator and verifier are migration
oracles, not a second production semantics. Preserve nominal types,
stable parameter and decision order, pre-state reads, atomic simultaneous
effects and refreshes, visibility/declassification, weighted outcomes,
denial semantics, and explicit unknown/resource exhaustion.

## First increment

The CFFI build pins v2-transition (5bf2d77551616f78f2089a08f067c8de7b22b9b6),
branched from v2-extensible at 820a0d745745f7fbc3df19bc8099a3702ce6d29f, and uses libcat89's
dependency resolver rather than enumerating src/*.c. The constraint binding
calls the native solver (or opt-in Z3) without Python callbacks. The common
libcat89 wrapper validates SAT witnesses. Operational errors and UNKNOWN
never imply UNSAT. The first native mechanics operation is cat89_finset_transition_apply:
a family of finite functions and precomputed point assignments produce a
new immutable family, atomically rejecting duplicate writes. Petrell's
Game._apply calls that operation; Game._apply_reference remains an
independent migration oracle. Field expressions and refreshes still use
the Python evaluator. The current binding reconstructs Python tuples and
can copy changed maps twice, so performance must be measured, not assumed.
No change to the Interregnum scenario or its policies is part of this
increment.

## Native extension sequence

1. Introduce generic transition-system handles and typed declarative
   finite-function expressions, with a reference interpretation and
   checked ownership. Keep the finite model independent of Petrell.
2. Transfer expression evaluation and simultaneous updates, derived
   closure, visibility, observation and refresh into native code. Compare
   every relevant result against the Python oracle.
3. Transfer admission, outcome resolution, scheduler and explicit PRNG
   state, with canonical menus and independently checkable witnesses.
4. Lower the same typed expressions into constraints. Add bounded
   enumeration, verification counterexamples and planning. Compare SAT
   witnesses with native interpretation; do not make a solver mandatory.
5. Introduce ACSet/DPO structural transitions and composition independently
   of the fixed-domain model. Do not silently change existing game rules.
6. Only remove Python mechanics after differential and benchmark gates pass.

All new mathematics belongs in libcat89 extensions, with representation-
neutral contracts in its foundation if genuinely generic. CFFI should
marshal data and manage handles, never implement an alternative evaluator.

## Interregnum acceptance

Baseline Petrell: 50faabc816827d254466f21d8a72e3113c904935.
Baseline libcat89: 7cec3c11d268711b583faa460b495b0ae62da90a.
Use separate checkouts and Python environments so a candidate binding
cannot contaminate the baseline. Record the pinned native revision, build
flags, Python/compiler versions and git cleanliness.

Both baseline and candidate, after installing their own native bindings:

    make test-binding
    make test-categorical
    python -m unittest discover -s tests -v
    make bench-interregnum SIZE=miniature DAYS=90 PHASE=5
    make bench-interregnum SIZE=miniature DAYS=90 PHASE=6
    make bench-interregnum SIZE=standard DAYS=30 PHASE=5

For semantic acceptance, use matching world and engine seeds, identical
suite, audit flags and event journals. Example (run in each checkout,
changing EXPERIMENT_DIR to the respective absolute output path):

    make experiment-interregnum SUITE=smoke JOBS=1 EXPERIMENT_DIR=/tmp/old-smoke
    make experiment-interregnum SUITE=smoke JOBS=1 EXPERIMENT_DIR=/tmp/new-smoke

Run the comparator from the candidate checkout:

    python -m examples.categorical.interregnum.experiments.compare /tmp/old-smoke /tmp/new-smoke

Require matching case sets, specification and initial digests, complete
runs, complete audits when enabled, activation/menu/command/outcome counts,
final digests, and exact event journals (including hidden state changes).
The comparator exits nonzero on any mismatch. An explicit --summary-only
opt-in allows comparison without journals but cannot establish equality
of intermediate trajectories. The independent accounting oracle remains
mandatory for correctness acceptance; retain events for the strongest
gate. Menu contents and observation noninterference still require the
existing focused differential tests; aggregate counts cannot prove them.

For timing, use the uninstrumented bench-interregnum target at matched
size, phase, seeds, compiler flags and hardware. Report CPU/wall time
and peak RSS over repeated runs; event journal timing includes
instrumentation and should not substitute for the uninstrumented results.
Expand to perturbations, sustainability, longitudinal and held-out suites
after smoke and miniature acceptance. Keep the existing phases and
scenario files unchanged while migrating mechanics.

The initial binding and effect migration have not yet been verified with a native
build or measured on Interregnum. Do not infer success from the existence
of these commands or tests.

## Second increment: finite expression execution

The native finset_expr extension evaluates typed topological DAGs over
finite ordinal columns and row-major total function tables. It also
implements Boolean fibre quantification. Native execution is the default
for the main evaluator; the original Python physical interpreter remains
available through InferencePlan(expression_backend="python"). The same
Interregnum phase 5/6 trajectory tests compare both expression and effect
execution. Nominal typing, checked shape arithmetic, eager semantics,
output atomicity, and independent reference checks remain explicit.

The host still compiles source specifications and binds quantifier variables,
plans indexed existential joins, handles observation scopes, orchestrates
SCC closure, manages refreshes, and resolves decisions. Those are subsequent
native migration steps, not completed features. C table buffers are cached
on immutable map wrappers and contain copied ordinal data; native fragment
fusion changes subexpression cache granularity. Performance and memory
must be compared before further optimization or deletion of the oracle.

## Third increment: native ordinal query primitives

libcat89's ordinal_query extension owns Cartesian enumeration with fixed
coordinates, cardinality-based conjunction selection, stable projection
representatives, equality indexes and bounded streaming of matching row
pairs. Petrell uses these by default, caching state-independent guard
schedules and bypassing distinct indexing where uniqueness is guaranteed.
State-local native indexes are discarded with the evaluator or recursive
approximant. Residual evaluation and dictionary binding remain in Python.
This is not yet a full native relational interpreter: expression scope,
join recognition, predicate dependency scheduling, SCC orchestration and
refresh/decision resolution remain host responsibilities. Do not duplicate
SCC analysis already exposed by libcat89's separate graph extension; assess
its provider requirements when converging the branches.

Acceptance run 48126665837 (Petrell 0c6898c857d65957deb2a2d97f1bc7f772a07a62):
strict C89 native suites, 24 binding tests and 110 categorical tests in
both native-only and Z3 builds passed. Seven-day miniature phase-5 and
phase-6 audited runs matched the original baseline's event journals and
final digests exactly. CPU seconds (single same-job matched runs):
phase 5 baseline 0.285286, candidate 0.279639; phase 6 baseline 0.302660,
candidate 0.298006. These small differences do not establish a speedup.
Longitudinal and large-world performance remain unmeasured; memory and
worst-case hash behavior need profiling. The query row budget is not a
hard byte budget. The original Python physical interpreter remains the
migration oracle, including its original binding and equality-join code.
