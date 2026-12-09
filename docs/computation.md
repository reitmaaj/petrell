# Computation API (v1 PoC)

The core in `petrell.computation.core` has no dependence on PMR, Datalog,
libcat89, or Proteus. A computation contract is identified by its operation
and representation. Providers advertise supported pairs and cooperative
resource limits. A request contains immutable canonical JSON; a response
contains independent execution status, semantic outcome, payload and
optional evidence. Registry rejects unsupported mandatory limits and invalid
response identity; providers cannot receive authoritative state.

## Network adapter

`ComputationComponent(registry, {(source, binding_name): Binding(...)})`
is a peer of PMR components. The caller must have a channel in both
directions. A PMR rewrite emits `send("solver","compute",ID,"binding")`.
The adapter captures the binding's declared input relations from the
caller's **pre-rewrite-wave** state and its positive Horn closure, as sets of
ground tuples. For multiplicities use explicit quantity columns. Neither
other local relations nor other components' states are sent. The request
is published at the barrier, not during the local wave. The provider
consumes it in a subsequent superstep, sending the response and zero or
more output rows atomically at the next barrier.

A response appears as `recv(Solver,"result",ID,Status,Outcome)`, with
outputs as `recv(Solver,Topic,ID,Field1,...)`. An absent outcome is the
empty string. PMR rules decide whether to consume and apply the result.
New values can arrive through these result atoms without changing PMR's
range-restricted rewrite syntax. Computation does not inherently advance
game time. Request IDs must be unique among pending requests from a sender
to a computation component; encode a game revision in them if stale
responses are a concern. No implicit state writes, retries or fallback.

`Binding.from_mapping` accepts a JSON object containing provider, operation,
representation, inputs (field to [predicate, arity]), outputs (field to
message topic) and limits. Model construction consists of projecting
relations into the declared contract. The first contract represents a
finite bounded integer linear minimization problem with these tables:

| Table | Columns |
| --- | --- |
| variables | string ID, integer lower, integer upper, integer objective cost |
| constraints | string ID, integer lower, integer upper |
| coefficients | constraint ID, variable ID, integer coefficient |

Variable and constraint IDs are unique. Each coefficient pair is unique.
Omitted coefficients are zero. Output `assignments` contains [variable, integer]
rows; `objective` contains one [integer] row. Infeasibility and unknown
results carry no assignments. All assignments are independently checked
against the exact integer model. Solver-reported optimality/infeasibility
is not independently certified; HiGHS uses floating-point tolerances.

Z3 also supports `constraint.satisfy/v1` with `smtlib2/v1`: one
`script` row containing a string of SMT-LIB declarations/assertions.
Its `assignments` rows contain symbol names and integer values or textual
Z3 representations. Use only trusted scripts. Additional contracts need
not use relational tables at the core API.

## Run

    python -m pip install -r requirements-computation.txt
    python -m examples.computation --provider highs
    python -m examples.computation --provider cp_sat
    python -m examples.computation --provider z3
    python -m pytest -q tests/test_computation.py

The transportation scenario declares its world, model rows and bindings
in PMR/Datalog and JSON. Python only loads/configures the generic engine.
All three providers should allocate four units by road, one by river,
at cost eleven. SciPy supplies the HiGHS backend; native libcat89 is not
required. Providers import optional dependencies only on invocation.

## Boundaries and deliberate v1 limitations

* Synchronous computation on staged mailboxes. Existing PMR policies and
  network behavior remain intact. Aborting a phase discards staged
  responses, not physical computation already performed. Providers must
  be side-effect-free with respect to the world and retry-safe; no exactly-once
  external effects or durable replay claims. IDs are not globally deduplicated.
* Values use canonical JSON rather than a binary value algebra. Operation and
  representation identifiers refer to documented contract schemas; generic
  schema discovery and validation are not implemented. The output cap applies
  to encoded payload and evidence, not the fixed response envelope or error's
  two null placeholders. Error/cancelled responses cannot publish output rows.
* Only cooperative timeout and registry output-size limits are supported
  by built-in providers; no subprocess isolation, memory enforcement,
  hard wall-clock guarantee, streaming, or asynchronous job scheduling.
  CP-SAT UNKNOWN/FEASIBLE do not prove timeout, so retain their semantic
  outcomes without inventing a termination reason.
* Finite integer linear models only in the common solver contract;
  continuous LP, nonlinear constraints, arbitrary symbolic model
  generation, proof certificates, and other model languages can be
  added as new contracts.
* The API permits any provider, including a human or LLM, but v1
  ships the three solver providers only. The existing player selector
  remains unchanged.
* The PMR adapter supports integer/string rows and explicit trusted
  projection bindings, not a general security sandbox. No external
  solver is invoked inside Datalog closure or PMR option enumeration.
