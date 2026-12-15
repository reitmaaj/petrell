# Experimental Proteus and Rosetta mechanics engines

These are independent optional engines. Existing PMR, categorical and LLM
entry points remain unchanged. No external dependency is imported until an
experimental engine is constructed.

## Run

Use sibling checkouts (Python 3.10+ for upstream implementations).

    git -C ../proteus checkout ee8e8ff66cb06285fe0a66dbe44c7627ce449744
    git -C ../rosetta checkout ac4dc614f635428965206298aea9bb5bad8dd375
    PYTHONPATH=../proteus python -m petrell.proteus examples/proteus/nim/game.proteus --moves 2 2 1
    PYTHONPATH=../rosetta python -m petrell.rosetta examples/rosetta/detective/game.json --moves search_registry read_case interview_witness
    PYTHONPATH=../proteus:../rosetta python -m unittest discover -s tests -p test_experimental_mechanics.py -v

Omit --moves for interactive play. Set PYTHONPATH to other explicit checkouts
for research. Tests skip absent optional dependencies; CI explicitly imports
both first so missing checkouts cannot produce a false passing integration gate.
The compatibility workflow checks pinned revisions on the integration branch
and upstream main on its schedule after merging. Both private upstream
checkouts require a repository Actions secret PETRELL_RESEARCH_READ_TOKEN
with Contents: read access to reitmaaj/proteus and reitmaaj/rosetta. The
default Petrell GITHUB_TOKEN cannot access them. Host/registry transport
tests run separately even without that secret:

    python -m unittest discover -s tests -p test_experimental_transport.py -v

The earlier CI run failed during private checkout, before engine tests.
The existing PMR, native migration and Interregnum workflows passed at
the preceding integration revision. Do not equate that with native engine
validation.

## Protocol v1

The host only transports decisions, displays actor-local views, enforces that
an offered decision belongs to the active actor, and publishes successful
advances. Engine state and specification remain opaque. Engine methods must
not mutate pre-state or perform irreversible effects. There is no common rule
language. Snapshots are trusted persistence records, not validated save uploads.
They identify the adapter, specification and imported dependency fingerprint.
The fingerprint includes checkout HEAD and tracked worktree diff where git
metadata is available, plus the directly imported source files. It does not
establish complete reproducibility of arbitrary installed dependencies or
untracked transitive modules. Use pinned clean checkouts for reproducible play. No arbitrary code sandbox is provided.

### Proteus

A native T or Lambda artifact named game receives a proper list containing
an operation name and arguments. Values are strings or proper lists; nil
encodes an empty list. This initial transport restricts the observation port,
not Proteus itself.

| Request | Native reply |
| --- | --- |
| [init] | initial native state |
| [turn, state] | actor string or nil |
| [observe, state, actor] | observation |
| [decisions, state, actor] | distinct decision ID strings |
| [advance, state, actor, decision] | [ok, next-state] or [reject] |

The program owns turn changes, outcome and legal moves, including Nim's
token consumption. The adapter does not implement these rules. Native limits
raise Inconclusive rather than an illegal-move result. A JSON manifest can select a source artifact and a checked route TM or TL.
The target runs using native M or Lambda execution without invoking T for
game steps. For example:

    PYTHONPATH=../proteus python -m petrell.proteus examples/proteus/nim/m.json --moves 2 2 1
    PYTHONPATH=../proteus python -m petrell.proteus examples/proteus/nim/lambda.json --moves 2 2 1

An advance may return [call, name, input, continuation]. The adapter
dispatches only explicitly configured pure capabilities and invokes the
native program with [resume, continuation, reply]. The native program owns
control flow, solver-result interpretation and admission. No commit occurs
until [ok, next-state]; missing results or the call budget stop the operation.
The Python API takes a mapping of names to (version, callable). Manifest
bindings use the existing Petrell computation registry, e.g.:

    "capabilities": {
      "solve": {
        "provider": "z3",
        "operation": "constraint.satisfy/v1",
        "representation": "smtlib2/v1",
        "version": "local-z3-v1",
        "limits": {"timeout_ms": 1000}
      }
    }

For this binding, input is a JSON string containing the declared payload.
The native reply is [status, outcome-or-empty, payload-json, evidence-json].
Timeout, error and unknown remain distinct. The provider API's limits are
cooperative except the registry's output limit; there is no hard sandbox.
Providers and versions are trusted host configuration. The call budget is
per advance, and the evaluation limit applies per native invocation, not
to an entire game. Providers must be pure; host commit cannot roll back
external side effects. No generic certificate checker is imposed.

petrell.proteus_migration.migrate(session, target, observers) provides a
bounded exhaustive gate for a pure running T game switching to a checked
TM or TL target of the same source. Run the demonstration with:

    PYTHONPATH=../proteus python -m examples.proteus.nim.migrate --route TM

It compares exact states, turns,
all declared observers' views and menus, and successors along every reachable
continuation from the committed state. The supplied observer domain must be
complete. Inconclusive or mismatched results leave the session unchanged.
This experiment requires a finite closed continuation graph and no provider
calls. It is not a general mechanically certified interactive migration
theorem; newly admitted profiles, cross-source migration and persistent
suspensions remain future work.

### Rosetta

A JSON game manifest references a native .ros theory, an actor, initial
information grouping, goal grouping and acquisition rules (id, requires,
grants). Group names resolve using the upstream parser. The native closure
decides whether prerequisites and goals follow; the generic acquisition
operation unions newly supplied atoms into the acquired set. No-op actions
are omitted. The model describes availability of information, not its values,
physical objects or truth of unknown propositions. Failure to establish a
goal does not assert its semantic impossibility. The multiplayer manifest instead specifies actors, a positive public turn
horizon, maps initial and goals keyed by actor, and actions with actor and
optional recipient. A transfer requires the sender to reconstruct the
transmitted grouping; it does not consume knowledge. Menus cannot depend
on recipient knowledge. Every scheduled actor may pass. Termination follows
the public horizon, not a private goal.

    PYTHONPATH=../rosetta python -m petrell.rosetta examples/rosetta/information_exchange/game.json --moves send_fingerprint send_motive pass pass

NetworkEngine.residuals returns native minimal residuals within the
information class of own knowledge union goal, bounded by candidate count.
NetworkEngine.plan returns a shortest local acquisition sequence within
remaining own turns, using closure-based breadth-first search with an explicit
state limit. Native minimal residuals order alternatives within the BFS;
if residual enumeration exceeds its candidate budget, ordinary BFS continues.
Residual ordering never prunes a valid path. It does not speculate about other players or optimize
communication. No plan means no plan in the finite local model, not semantic
impossibility.

### Executable articulated Rosetta contracts (R4/R5)

A manifest with a contracts mapping selects the finite realization adapter.
It supplies finite domains for concrete state slots, their initial values,
an explicit terminal pattern and a public controller slot for multiple
actors. Every contract independently declares an entire admissible joint
domain (columns and rows of string values), with a native .ros theory.
Column names refer to articulated information, e.g. PreMode and PostMode,
not mutable propositions. Equations from the theory must hold in both
directions on the declared domain. Different contracts have separate
contexts; identically named atoms do not imply shared semantics.

A transition action maps input columns to pre-state slots and output
columns to destination slots. Its finite table must determine outputs
uniquely from inputs. Admission additionally requires Rosetta closure
to establish output reconstructibility and the concrete input tuple to
lie in the table domain. Assignments execute atomically using the pre-state.
The finite checker computes the actual values; Rosetta itself does not
execute its equivalence assertions. This supports irreversible changes
without claiming that PostState determines PreState.

An admit action records a proposed equation. Both directions must hold
on the complete declared finite model. The action changes only the
local theory, not concrete state. Engine.discover enumerates all
inclusion-minimal determinants of a target within an explicit candidate
pool; exhaustion raises Inconclusive. Engine.admit_relation validates a
candidate and returns a fresh immutable state, without publication or
upstream theory modification. The caller must enforce authority for that
administrative operation; in-game admissions use the ordinary decision
interface. Snapshots revalidate admitted equations on restoration.

    PYTHONPATH=../rosetta python -m petrell.rosetta examples/rosetta/realized_lock/game.json --moves learn_unlock unlock
    PYTHONPATH=../rosetta python -m petrell.rosetta examples/rosetta/nim/game.json --moves 2 2 1

The lock example discovers that Key suffices to determine PostMode and
PostKey. A reset/unlock transition overwrites mode and consumes the key.
The reverse correspondence fails: distinct prior modes can produce
identical post-state values. No atom omission implements mutation.

This is exact relative to the declared finite joint domain, not a proof
that a sample exhausts a real system. The adapter trusts the game author's
domain completeness and provides no probabilities, executable arbitrary
correspondences, hidden concrete values, unbounded domains or unrestricted
runtime extension. It implements generic table realization and admission,
not a new Rosetta foundational rule.

### Comparative public Nim (C1 first benchmark)

The Rosetta Nim model uses independently specified finite move tables and
native directional reconstructibility; Proteus executes its own T program.
The comparison explores every reachable state and legal transition from
the common five-token initial condition, comparing public observations,
actor, legal menus, terminal states and rejected moves. A separate recursive
oracle checks the complete normalized reachable state set. The test does
not establish equivalence for arbitrary other games, partial information,
or dynamic communication.

    make test-experimental-mechanics

Independent finite-model checker tests run even without upstream checkouts:

    python -m unittest discover -s tests -p test_finite_information.py -v

Full integration still requires the private repository credential.

## Heterogeneous component networks (C2)

The experimental mechanics_network API composes opaque engine states.
A Port declares a trusted pure emit function and a batch receive function.
A Network has explicit directed (sender, recipient, topic) channels. One
optional local decision per component is staged from the previous committed
snapshot. Messages are routed after all local actions; reception does not
enable another action in the same barrier. The router assigns sender identity.
Invalid decisions, unauthorized channels, message budget exhaustion or rejected
reception prevent publication of the entire barrier. Inputs and callbacks
must be pure and state immutable; external side effects are not rollbackable.
The canonical delivery order is component name and sender emission order.
No delivery acknowledgement is implicit. This is a trusted in-process
network, not authentication, durable delivery, or a side-channel guarantee.

The Proteus port invokes native emit and receive operations. Rosetta's initial
network port binds declared acquisition decisions to outgoing reconstructible
groupings, and accepts only exact configured sender/topic/grouping triples.
A trusted source supplies information availability, not a new equivalence.
The receiver's local knowledge cannot veto a sender's menu. A component with
no active actor can still receive messages; global termination is controlled
by the application, not inferred from local inactivity.

    PYTHONPATH=../proteus:../rosetta python -m examples.heterogeneous.investigation.run

The scout and archive independently compute their local mechanics. The first
barrier delivers a clue; the second delivers the reconstructible identity.
The combined snapshot records opaque component snapshots and network identity.

## Extensible native profile boundary (P5 first increment)

proteus_profiles.Registry accepts trusted Profile providers with name,
version, preparation and admission-verification functions. Preparation
returns a Prepared native execution callback and artifact/evidence identities;
the verifier must accept the prepared artifact and evidence before an engine
can be created. Petrell does not dispatch on formalism names or inspect their
native syntax. The generic controller port uses immutable strings and proper
lists, supports bounded pure computation calls, and binds snapshots to profile
and artifact identities. The provider owns native representation, execution
limits and the validity of its admission verification. A finite mock runtime
tests host independence; it is not evidence of admitting a new universal
formalism. proteus_builtin_profile bridges the existing native M/T/Lambda
adapter through the same port. The existing CLI remains unchanged.
Integrating future Proteus self-admitted profiles requires a corresponding
upstream provider; arbitrary new profiles are not certified by registration.
General certified migration of active computation continuations remains open.

## Finite representation discovery (C3 first increment)

    PYTHONPATH=../proteus:../rosetta python -m examples.heterogeneous.representation.run

The representation module explores every reachable legal continuation of a
pure finite engine under explicit state/edge limits. An administrator supplies
candidate feature functions; each yields a string. Exact snapshot identities
serve as the target column in a finite joint model. Minimal determinants are
enumerated and checked in both directions. The resulting exact equivalences
are admitted into a Rosetta diagram with the complete finite graph as their
justification. A table codec implements forward/backward reconstruction and
rejects states or representations outside the discovered domain.

The Nim example asks whether Actor, Pile and Winner suffice to represent
native state, and which inclusion-minimal subset suffices. The test expects
Actor and Pile alone, since the terminal winner is determined by them on
the reachable graph. This is finite representation discovery, not induction
of an arbitrary abstraction, proof of general equivalence, or generation of
a new native Proteus implementation. The codec retains a lookup table;
no performance or storage improvement is claimed. Complete menus, faithful
snapshots, determinism and pure feature functions are required. No partial
result is published if the graph does not close within the budget.

## Development boundary

Keep upstream-specific imports in adapter modules. Do not fork either project,
force a shared representation, or change its axioms to suit Petrell. Pin
working revisions, test newer revisions separately, and update pins only after
passing the conformance suite. Existing engine APIs are not yet adapted to
this new experimental boundary. No native solver or Lean dependency is required for the initial Nim and information exchange examples. Optional solver dependencies are loaded on invocation.
