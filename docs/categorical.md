# Categorical backend (experimental)

## Build

Check out libcat89 at 5bf2d77551616f78f2089a08f067c8de7b22b9b6
(on v2-transition, based on v2-extensible) and run its own verification gates first.

    CAT89_SOURCE=/absolute/path/to/libcat89 python -m pip install ./bindings/cat89
    python -m unittest discover -s bindings/cat89/tests -v
    python -m unittest discover -s tests/categorical -v
    python -m unittest discover -s tests -v

The binding compiles a separate C89 PIC archive; the generated CFFI code
links it. The source list is resolved by libcat89's selected-extension
profile; Z3 is opt-in with make binding WITH_Z3=1. Python 3.9+, CFFI, compiler and archiver required for this backend.

## Semantics

A world is an immutable tuple of typed total function tables. Nominal
types remain distinct even if their underlying finite ordinals have the
same cardinality. A relation is a Boolean-valued function. An execution
is a generating arrow in a lazy native free category of world snapshots;
paths compose via libcat89. The revision is a session token, not part of
the semantic state. Execution witnesses are distinct from decisions.

The reference evaluator constructs FinSet functions, evaluates table reads
by composition, Boolean operations and quantification by native predicate
operations, and mutually recursive positive predicates by native fixed-point
iteration from bottom. Python constructs parameter rows and effect updates.
No global set of worlds is materialized during ordinary gameplay.

## Format

The JSON specification contains:

- types: nominal finite domains, arrays of unique nonempty strings. Bool
  is built in. Agent must be nonempty.
- fields: args (list of types), returns (type), initial (flat row-major
  array of values), visibility (public/private/hidden, default hidden),
  mutable (default true). Private fields have Agent as first argument.
- predicates: optional named Boolean definitions, each with params (ordered
  mapping from variable name to type) and body. Recursion is simultaneous
  positive least-fixed-point recursion; predicates cannot occur inside
  negation, equality, or lookup indices in predicate definitions.
- observations: optional named expressions using the implicit Agent
  variable self. These explicitly reveal derived information to that agent.
- visible_predicates: optional list of public derived predicates. True
  ground tuples appear in every agent's observation. Private or hidden
  predicates cannot be exported.
- invariants: optional named closed Boolean expressions.
- terminal: optional public closed Boolean expression (default false).
- controller: optional public closed Agent-valued expression identifying
  who controls the next decision. If absent, any agent may propose.
- goals: optional named closed Boolean expressions for strategic analysis.
- decisions: named rules with params, by (an Agent parameter), requires
  (default true), and outcomes. Each outcome contains effects, when
  (default true), weight (positive integer, default one), reveal (default
  false). Effects specify field, at (argument expressions), value.

Expressions are arrays:

    ["var", "a"]
    ["const", "Place", "gate"]
    ["get", "location", ["var", "a"]]
    ["pred", "reachable", ["var", "x"], ["var", "y"]]
    ["obs", "breeze"]
    ["eq", e1, e2]
    ["and", e1, e2, ...]
    ["or", e1, e2, ...]
    ["not", e]
    ["exists", "x", "Place", predicate]
    ["forall", "x", "Place", predicate]

Equality requires identical nominal types. Quantifier variables cannot
shadow existing variables. Observation references are legal in decision
guards only. Guards may access public fields, the owner's private fields
with the owner variable as first argument, public derived predicates, and
explicit observations. No hidden outcome test filters a menu. The public
terminal condition cannot inspect private or hidden fields.

Every outcome's effects read the same old world, with duplicate writes
rejected; there is no effect-list ordering semantics. Outcome selection
uses explicit integer weights, not span multiplicities. A rule can
deliberately model unsuccessful attempts as outcomes. Game.execute_round
accepts one proposal per agent from one snapshot and serializes them in
canonical or seeded-random order, revalidating each guard. A proposal
invalidated by an earlier execution yields a denial event and identity
state change. This is not a parallel monoidal scheduler; declared denial
effects require explicit unsuccessful outcomes.

## Verification

    python -m petrell.categorical examples/categorical/treasure/game.json --verify --explore

The finite verifier checks the initial invariants and all valuations of
mutable fields (immutable fields remain fixed), restricted to invariant
states. It checks outcome totality, nonoverlapping effects, and invariant
preservation for every admitted decision/outcome. Results are proved,
disproved with counterexample, or unknown on resource exhaustion. The
reachability explorer checks serial nondeterministic executions for safety,
deadlocks and existence of a terminal. No guarantee of a winning strategy
is implied by reachability alone. With an explicit controller and a named
goal, --winning AGENT GOAL computes a finite perfect-information reachability
game: an agent-controlled state requires some command whose every outcome
is winning; opponent-controlled states require every command and outcome to
be winning. A non-goal deadlock loses. Native quantification and a least
fixed point compute the winning region; the extracted strategy decreases
the first-entry rank. This analysis uses authoritative states and is not
an executable hidden-information NPC policy.

Menu noninterference follows from the conservative visibility type check:
equal observation facts and identical public types/specification imply equal
command descriptions. Outcome totality must separately hold to avoid
state-dependent failure. The renderer receives only local observations,
local command descriptions and explicitly revealed local outcomes.
The application is a trusted local simulation, not a hostile-code sandbox.
The hot-seat CLI does not conceal earlier console output from other players.

## Examples

- treasure: two proposals for one unique resource.
- wumpus: six-room reduced Hunt the Wumpus, with fixed hidden hazards,
  single-tunnel shooting, three arrows and explicit warnings. Not a port
  of the classic 20-room game or its bat/crooked-arrow mechanics.
- psyche: competing cognitive networks make control proposals, with
  declarative unsuccessful outcomes modifying private frustration.
- ashford: a small adventure with inferred quests, scarce supplies, persistent
  promises, a dynamic passage and a risky alternative. Two checked runthroughs
  demonstrate different quest orderings and an injury-created quest.

Use --runthrough PATH to replay a JSON script of named decisions, their
arguments, a seed, and optional before/after observation and outcome
assertions. A script cannot override admission or execute an effect directly.
The runthrough prints visible state changes and can render narrative with
--presentation llm. The dedicated categorical renderer combines committed
consequences and the next human menu in one frame, and does not interpret
empty legacy PMR fields as evidence of inaction.

The generic CLI supports a named human, all humans, or autonomous random
selection. Use --presentation llm with the existing configuration. The
categorical CLI does not implement spectator or trace modes.

## Limits of this first implementation

No SMT backend, symbolic proof terms, general module gluing, dynamic domain
allocation, simultaneous independent tensor execution, partial-information
strategy synthesis, optimized sparse/incremental query planner or textual DSL yet.
The reference evaluator can materialize large finite parameter products;
max_cells bounds individual tables and query row sets. Native free-category
tokens persist for the lifetime of the game. The CFFI package covers only
the subset of libcat89 required by the reference engine. Native library
build and test verification remain outstanding.

## Declarative command preferences

A rule may declare preferences: a list of objects with when (an
observation-safe Boolean expression over its parameters) and weight
(a signed integer between -1000000 and 1000000). An autonomous agent
chooses the admitted command with maximum sum of satisfied weights.
Ties use stable menu order; games without preferences retain seeded
uniform selection. This is reactive decision ranking, not strategic
search or an LLM policy. Human menus are unfiltered by preference.

Runthrough steps can supply {"actor": "...", "auto": true} instead
of a named decision and arguments. These execute the same autonomous
policy as the CLI, while retaining before/after and outcome assertions.

An immutable field can set observe to false to omit its fixed table
from observation output. This does not change its visibility to
expressions or its value within the specification. Mutable fields
cannot opt out through this flag. Observation-safe preference and
menu claims assume the same specification, including static tables.

## Public execution records

Outcome reveal defaults to false (actor sees the attempt only), true
reveals the outcome to the acting agent, and "public" reveals the command
and resolved outcome to every agent. This is explicit declassification in
the game specification; use it only for outcomes intended to be public.
The existing visibility checks for menus and preferences remain unchanged.

## Command phases and autonomous activations

A public controller expression can schedule commander agents and subordinate
unit agents in a declaratively specified sequence. Persistent missions are
ordinary typed state, not queued Python functions. Unit decisions read their
mission and current world, and autonomous preferences resolve choices.
The generic CLI flag --coalesce (one human and explicit controller required)
accumulates visible execution records between human menus. It changes only
presentation cadence, not scheduling or the --rounds primitive-step budget.
The replay engine can still examine every primitive step.

The runtime caches only the most recently evaluated immutable snapshot,
so its native predicate closure can serve admission, selection, observation
and execution without recalculation. Controlled games enumerate only the
scheduled agent's menu in the CLI.

## Stateful intelligence and scoped events

A refresh declaration maps a mutable field name to ordered typed params,
a value expression and an optional when condition. Its parameter types
must match the field's argument types. All refreshes run at initialization
and after ordinary effects, simultaneously, using one provisional world
with the preceding memory values. A false condition retains the cell's
previous value. Rules cannot directly assign managed fields. Refreshes
are explicit declassifications when they copy hidden world facts to a
private or public field. Store observer-indexed memory in private fields;
the existing visibility check then prevents guards/preferences from
reading other agents' memory or hidden authoritative fields. Refresh
state participates in snapshot equality, reachability, replay and branching.
It is not a trusted external cache. Use ["if", condition, true_branch,
false_branch] for a typed conditional expression.

An outcome with reveal: true may specify an audience Boolean expression
over the rule parameters and the reserved Agent variable observer.
It is evaluated in the pre-state. The actor always receives its own
revealed outcome; additional recipients are selected explicitly.
Do not declare an audience that exposes hidden command information.
Replay --human NAME restricts displayed events and observations to that
viewer; checked assertions continue to use the acting agent's view.

This mechanism protects against unauthorized reads through the supported
menu and preference evaluator, not arbitrary trusted Python code, malicious
specifications, or side channels. Full-state strategy and exhaustive
verification are offline analysis tools, not observation-safe policies.

## Structured hex boards

The optional top-level board declaration replaces hand-enumerated spatial
tables. Rows contain one terrain character per axial (q,r) cell, with "."
representing absent cells. The legend specifies ground, positive entry
cost and elevation for each symbol. Names label selected cells; objectives
and orderable identify cell IDs hQQ_RR; sensor_radius gives an unweighted
graph radius per Kind. The compiler constructs Zone, Distance and Height
types and ordinary public ground, height, higher, adjacent, distance,
nearer_distance, objective, orderable and sensor_range fields. Reverse
Dijkstra computes the directed weighted distance to each destination.
A step toward a destination can test adjacency plus the two distance
values, avoiding a cubic destination/source/next lookup table.
Distances ignore current occupancy; order execution still checks occupancy
and resolves failures. The map is finite, connected and budget-checked.
--map prints a textual board with current and last-known contact markers
from the observation only, never from authoritative hidden position fields.

## Flat presentation event records

Presentation and symbolic replay represent visible events using scalar
facts of fixed arity:

    event("e1","advance_to","attila")
    argument("e1","a","attila")
    argument("e1","u","gepid_reserve")
    argument("e1","to","h04_03")
    outcome("e1","ordered")

The argument relation retains every named command parameter, including
the actor binding. A nonrevealed outcome instead supplies attempted("e1").
The event ID is local to the frame (or one symbolic replay step), assigned
in chronological order to visible events only. Distinct occurrences of
identical commands receive distinct IDs; hidden events contribute no facts
or ID gaps. The trusted event, outcome resolution, command menu, replay
assertions and scenario schema are unchanged. IDs are not persistent world
objects. Presentation chunks keep each event's facts together; if a whole
event exceeds the request limit, the existing symbolic fallback applies.

## Inference execution plan

The typed specification remains the source of truth. The finite reference
evaluator is retained as ReferenceEvaluator for differential tests.
The normal evaluator uses one reusable InferencePlan per Game:

- SCC dependency ordering: evaluate acyclic predicates once and iterate
  recursive components from bottom using the native fixed-point operation.
- Reuse field morphisms whose immutable tables are unchanged. Reuse
  unaffected predicate components; propagate invalidation only when a
  recomputed predicate differs extensionally. Restart dirty recursive SCCs
  at bottom, including after deletions.
- Evaluate refresh declarations simultaneously against the provisional
  world, then validate the refreshed successor and retain that evaluator
  for the next activation. No predecessor evaluator chain is retained.
- Cache bounded state-independent ordinal, parameter-domain and
  quantifier projection representations. Constants and variables can
  supply index vectors directly; lookup remains native composition.
- Infer admitted decisions by joining partial bindings for guard conjuncts.
  Each term introduces only its own unbound variables, evaluates distinct
  projected bindings, and filters before extending remaining parameters.
  Canonical rule and parameter order is restored before issuing decisions.
  This is a general finite join plan, not a game-specific indexed solver.
- Batch preference evaluation by rule, maintaining existing stable
  tie-breaking and the no-preference seeded uniform selection.

Guard and preference batches bisect on an intermediate cell-limit error
until the expression fits, or until a single binding exceeds the limit.
The cell budget remains a bound on materialized intermediate relations,
not a bound on total cumulative work. All visibility and admission checks
remain in force. The reference evaluator retains the original dense
synchronous strategy and can reject a larger intermediate that the
optimized plan avoids.

This increment does not implement a general native expression compiler,
cell-level incremental recursive maintenance, or automatic recognition of
specialized native reachability closures.

The evaluator additionally memoizes bounded scalar queries within one
immutable world, and shares repeated refresh expressions within a single
simultaneous refresh. Cached parameter rows are read-only.

To rebuild and run the complete categorical checks and a checked campaign
benchmark (Linux GNU time):

    make binding OPT=-O2
    make test-binding
    make test-categorical
    make bench-categorical
    make bench-categorical SCENARIO=ww2_crossroads RUNTHROUGH=standing_orders VIEWER=allied

The benchmark includes complete rule admission, outcome resolution,
observation and invariant checking. It discards symbolic output, not
inference work. Record wall/CPU time and peak RSS. The same pinned
libcat89 revision and compiler optimization level should be used for
before/after comparisons.

## Declaration modules and headless simulation

A specification can instead contain only a modules array. Each module has
a unique name, declarations containing ordinary specification sections,
and optional requires with types (names), fields (name to args/returns
signature), predicates (name to ordered argument types). All imports must
be supplied by another module, except built-in Bool. Modules can be
mutually recursive. No declaration may override another; compilation
performs the usual complete nominal type, visibility and budget checks.
The generic compose_modules function produces an independent monolithic
specification. No runtime callbacks, filesystem reads, or name resolution
outside that composition participate in the language.

    python -m petrell.categorical SPEC --simulate --rounds 10000 --seed 7

Simulation requires an explicit controller. It executes the same admitted
decisions and autonomous preferences as interactive play, without an
observer or renderer, failing on a nonterminal empty menu. Exit 0 denotes
a terminal world; exit 2 denotes an exhausted activation budget. The JSON
report includes command/outcome counts, semantic history size, final state
digest, CPU and wall time, and inference work counters. The report excludes
initial compilation; use GNU time around the process for whole-process RSS
and timing. Headless measurements deliberately exclude rendering costs.

The free-category binding uses the indexed native constructor. Canonical
Python labels receive stable ordinal tokens, and edges use their ordinal
endpoint pair plus the original generating key. Equal semantic labels
still intern to the same vertex; the execution graph is not truncated.
Expected vertex interning cost is amortized constant in history size.
Native object/morphism provenance scans and hashing of Python semantic
labels remain separate costs.

## Typed shortest-path ranks

An optional paths section declares read-only derived finite functions.
For example rank has source and target (immutable public Edge -> Vertex
fields), enabled (public Edge -> Bool), seed (immutable public Family ->
Vertex), and distance (nominal domain of string labels "0" through
"|Vertex|-1", then "unreachable"). The output Family x Vertex -> Distance
is available through get but not part of mutable snapshot storage or
automatically emitted in observations. Modules can import path names.
The compiler checks all signatures, visibility, immutability and budgets.

Semantics: reverse reachability along enabled directed edges, with each
family's seed at rank zero and first-discovery rank equal to shortest
unweighted path length. Reference evaluation uses independent reverse BFS;
the normal evaluator uses libcat89's implicit family-product indexed
least-fixed-point capability, reusing unchanged rank morphisms and
updating the native solver after mask changes. Predicate dependencies on
rank functions participate in ordinary invalidation. The solver cache is
not semantic state and accepts arbitrary historical branch masks.
The distance sentinel is the final ordinal. Use a static successor
function on Distance to admit exactly rank-decreasing edges without
a quadratic comparison table.

## Physical finite-map evaluation

The optimized evaluator hash-conses typed expressions into canonical
DAG nodes. An evaluation frame computes intermediate ordinal vectors
directly by mixed-radix finite table lookup, pointwise Boolean operations,
selection and quantification. Native morphisms remain the representation
of stored/derived functions, the public eval boundary, and the native
fixed-point and path-rank capabilities. The original ReferenceEvaluator
remains unchanged and independently materializes the dense native maps.

Existential conjunctions with separable equalities are automatically
planned as indexed pullbacks: witness-only terms filter the inner domain,
equality keys index its fibres, outer-only terms filter the outer domain,
and residual terms run only on matching bindings. Multiple equality keys,
duplicate outer rows and empty domains are supported. Other quantifiers
retain the general finite-product evaluation. Residual matches run in
bounded batches; a sparse indexed query can succeed where dense product
materialization would exceed the physical budget.

Frame-local vector sharing uses canonical expression identity and row
identity, retaining rows until eviction; scalar sharing uses the values
of the expression's free variables and the observation viewer. Scalar
and fibre caches clear whenever derived approximants change, including
each recursive fixed-point pass. Only the current evaluator retains
these caches. Invariant results, including false results, may carry to a
successor only when every referenced stored/derived morphism is identical
to the predecessor's. The same rule applies across historical branches.
No checks are skipped on the basis of which command was chosen.

Simulation counters now report indexed_quantifiers, join_index_rows,
join_index_reuses, join_residual_rows, scalar_cache_hits,
vector_cache_hits, invariant_evaluations and invariants_reused when
nonzero. Measure them against the unchanged phase-three workload.
No binding rebuild or scenario modification is needed.

## Native mechanics migration

The native binding now exposes finite CSPs using the libcat89 reference
solver and optional Z3 backend. This is infrastructure, not an SMT
lowering of the Petrell game language. Ordinary outcome point assignments now use the native finite-transition
extension. All indices and values still evaluate in the existing Python
pre-state evaluator. Duplicate writes are rejected in C and the existing
Python implementation remains a differential oracle. Refreshes, admission,
visibility, scheduling and verification still use the existing evaluator.
See [native mechanics migration](native-mechanics.md) for the architecture
and acceptance gates.

The native expression migration compiles maximal quantifier-free typed
fragments to finite DAGs. The C interpreter validates nominal types,
operand topology, arities and table shapes, and executes the fragments
without callbacks. Dense quantifiers reduce in C, including empty fibres;
Python still binds variables and observation scope, plans sparse joins,
and orchestrates fixed-point closure. The old physical interpreter can
be selected for differential tests via InferencePlan(expression_backend=
"python"). The independent dense reference evaluator is unchanged.

The native query migration moves parameter enumeration, guard selection
and equality-join indexing into libcat89's ordinal_query extension.
The host caches static guard schedules, skips redundant distinct indexes
for full projections and retains bounded state-local join caches. Native
join pairs stream in outer-row then witness-row order; residual tests
retain the existing batched evaluation and cell limits. Python continues
to lower lexical scopes, construct projected bindings, and orchestrate SCC
closure. The Python physical oracle also retains its original join path.
