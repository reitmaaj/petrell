# Test pyramid and frozen-engine hardening report

Engine frozen at d19488b7d331ca7c54d1b7a880a3f04843abdb71.
This test-only change does not modify production code or scenario rules.

Run from the repository root:

    python -m unittest discover -s tests -v
    python tests/mutation_check.py

Optional coverage (install coverage separately):

    python -m coverage run --branch -m unittest discover -s tests
    python -m coverage report --include='*/petrell/*'

## Original frozen-engine results

161 test methods: 155 passed, six expected failures, no unexpected failures.
2,637 lines of Python tests and mutation harness versus 891 lines of Python
engine source, counting physical lines including comments and whitespace
(2.96:1). Examples and benchmarks are excluded from the engine denominator.
701/702 engine statements covered. Combined branch/statement coverage
reported by coverage is 99% rounded. Two partial branches remain.
All 18 selected mutations were detected by the test suites in disposable
source copies. This is a targeted mutation experiment, not an exhaustive
mutation score. Tests use only the standard library; coverage is optional.

## Pyramid

- Text conformance: grammar, malformed documents, identifier normalization,
  escaping, arbitrary-precision integers, canonical printing, alpha-renaming,
  parse/print round trips, 1,200 deterministic token-fuzz inputs.
- Calculus: independent finite-domain propositional grounding oracle, 144
  exhaustive small multiset/edge configurations, 450 states across 90
  generated recursive programs, all small batches up to three transitions,
  250 randomized maximality cases, indexed joins and dependency groups.
- Network: independent mailbox simulation over 180 barriers, multiple waves,
  inactive recipients, self-messages, fan-in/fan-out, conflicts, bad routes,
  failed selectors, stale selections, interrupts, reentrancy, abort/retry,
  and all six execution permutations of three components.
- Scheduler and CLI: initialization, budget fragmentation/resumption, atomic
  brain submission, world failure, passes, malformed files, Unicode output,
  invalid arguments, subprocess replay reproducibility across hash seeds.
- Scale: 1,200-predicate dependency chain, 600-site mutable reachability,
  dense graph with alternate proofs, 600 independent resource rewrites,
  snapshot churn, 160 idle components, 200 barriers, 48-client fan-in.
- Scenarios: the old replays remain; an independent ordinary Python melee
  model checks legal actions, per-round movement, damage, healing, charges
  and victory for five generated games and two targeted edge cases. Further
  tests cover explicit passes, sole requests and budget-fragmented replays.

## Defects identified in the frozen baseline

The frozen baseline recorded six expected-failure tests for these issues:

1. Valid PMR rules with wide bodies exceed the recursive matcher's Python
   call-stack budget. Replace recursive matching with an explicit stack or
   compiled iterative execution.
2. Wide Horn bodies have the same limitation.
3. Negative multiplicities passed directly through the Python API are not
   rejected. Counter operations can silently discard them.
4. Fractional multiplicities passed directly through the Python API are not
   rejected.
5. The Document constructor does not reject unsupported Python constants,
   such as floating-point values, which the text grammar does not support.
6. The Document constructor does not reject invalid predicate identifiers.

The first two concern valid textual programs. The last four concern
validation of direct Python inputs outside the intended finite multiset and
text term domains, not corruption observed with valid parsed documents.
The tests deliberately use a lowered recursion limit to reproduce the
wide-rule problem deterministically.

Other scope boundaries remain: trusted Python policies/rules are not an
authentication boundary; callback side effects cannot be rolled back; the
engine does not guarantee termination for unrestricted rewriting. Tests do
not establish formal correctness, unbounded scalability, thread safety,
or resistance to arbitrary resource exhaustion. No external fuzzing engine,
cross-version test matrix or memory-exhaustion campaign was run.



## Corrective follow-up

All six reproducers now pass as ordinary tests. The matcher uses an explicit
depth-first stack of suspended candidate iterators; it preserves canonical
ordering and restores bindings and resource reservations on backtracking or
early generator close. Rule width is no longer constrained by Python's call
stack. Search can still grow combinatorially.

Documents and evaluator programs reject invalid identifiers and constants.
Public multiset evaluation and state printing reject negative, fractional or
Boolean counts, including values equal to a cached integer count. Validation
precedes snapshot lookup. Zero counts remain legal and unobservable.
Batch application validates transition atoms, including guards. Component
names must be nonempty UTF-8-encodable strings so routing cannot manufacture
invalid source constants. Low-level Atom/Var constructors remain simple value
objects; validation occurs at program, state and application boundaries.

No language, message scheduling, canonical menu ordering or resource
arbitration changes. All 167 tests pass without expected failures; all 18
targeted mutants are killed. All 33 benchmark repetitions pass their
correctness assertions. On the same shared Linux/Python 3.13.5 environment,
median melee round latency is 24.32 ms (previous 26.26), transit-64 dispatch
cycle 4.68 ms (previous 4.96), and relay-32 barrier 22.57 ms (previous 22.40).
All workload medians are within approximately 18% of the previous optimized
baseline; these are noisy historical comparisons, not controlled speedup
claims. Memory, exhaustive fuzzing, and cross-version validation remain
outside this corrective pass.
