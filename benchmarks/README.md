# Whole-workload benchmarks

Run from the repository root with assertions enabled (do not use Python -O):

    PYTHONHASHSEED=0 python -m benchmarks --repeat 3
    PYTHONHASHSEED=0 python -m benchmarks melee transit-64 relay-32 --repeat 1 --profile

The harness runs actual Game and Network APIs, with no mocks, human delays,
menu rendering, artificial sleeps or external dependencies. Each repeat builds
a fresh simulation, checks the results and measures wall-clock time with
perf_counter. JSON lines include every whole-case timing, their median, and
pooled median and maximum latency of the indicated work unit. Whole-case
timings include setup/parsing and correctness checks. Unit latencies exclude
setup and the final correctness checks; the game initialization phase is
reported separately. Profiling runs are separate from timing samples.

## Workloads

- Observatory: recorded cooperative game, seed 0, 10 physical rounds plus
  final acknowledgement; 21 world waves including initialization. Alice wins.
- Melee: recorded eight-player game, seed 0, 12 physical rounds plus final
  acknowledgement; 152 world waves including initialization. Fighter wins.
- Transit: four close/open cycles on a directed corridor with a central
  bridge. Independent clients submit concurrent route queries to the near
  or far side. Recursive Horn reachability must retract and recover as the
  bridge changes. Five barriers per cycle. Checks every client's result counts.
- Relay: a ring of independent components, each with a distinct group of
  parcels. Four barriers move all parcels one hop each. Checks every final
  inbox for exact payloads, counts and immediate sender.

## Baseline

Engine commit 218113ab93adbf6f8835e1436c7fed2dbba99ac6.
CPython 3.13.5, Linux x86-64, virtualized AMD EPYC 9V74, container with
a four-CPU quota. Single-threaded engine. Three serial repeats per case;
wall-clock figures, not dedicated-machine guarantees. All 33 runs passed
their correctness assertions.

| Case | Workload size | Median total (ms) | Median unit (ms) | Max unit (ms) |
| --- | --- | ---: | ---: | ---: |
| observatory | 11 rounds | 36.8 | 3.04 | 51.68 |
| melee | 13 rounds | 8518.1 | 665.38 | 763.68 |
| transit-16 | 16 sites, 8 clients | 42.2 | 10.45 | 13.00 |
| transit-32 | 32 sites, 16 clients | 174.7 | 43.53 | 44.55 |
| transit-64 | 64 sites, 32 clients | 959.4 | 234.22 | 279.45 |
| transit-long | 64 sites, 8 clients | 885.9 | 221.57 | 279.90 |
| transit-busy | 16 sites, 32 clients | 68.6 | 16.90 | 22.66 |
| relay-8 | 8 nodes, 16 parcels/node | 20.9 | 5.00 | 5.59 |
| relay-32 | 32 nodes, 32 parcels/node | 228.7 | 53.79 | 67.80 |
| relay-wide | 32 nodes, 16 parcels/node | 77.1 | 17.99 | 26.08 |
| relay-busy | 8 nodes, 32 parcels/node | 57.5 | 13.10 | 22.52 |

Unit = game scheduler round (including final acknowledgement), five-barrier
dispatch cycle, or one relay barrier, respectively. Max is an observed maximum,
not a percentile. Small cases show scheduling/cold-start noise. Peak RSS,
long-running memory growth and actual distributed transport are not measured.

## Profiles and optimization priorities

Separate cProfile runs, percentages based on reported profiler total time.
Cumulative times overlap; do not sum them.

| Function | Melee (31.664 s profiled) | Transit-64 (3.501 s) | Relay-32 (0.578 s) |
| --- | ---: | ---: | ---: |
| closure | 29.972 s (95%) | 3.443 s (98%) | negligible |
| bindings/match | 18.804 s (59%) | 2.257 s (64%) | 0.025 s (4%) |
| make_index | 8.363 s (26%) | 0.874 s (25%) | 0.035 s (6%) |
| maximal_batch | below top 30 | below top 30 | 0.365 s (63%) |

The melee executes 562 closure calls, 256 applications and 306 option
enumerations. More than one million format_atom calls occur during repeated
index building. The 64-site transit case with only eight clients takes about
21 times the 16-site case with eight clients; raising clients from 8 to 32 at
16 sites costs only about 1.6 times. This isolates recursive closure as the
primary scaling issue for this corridor workload.

1. Reuse an immutable snapshot's closure and indexes between enumeration and
   application. Validate guard membership against the exact pre-state version;
   never trust stale external transition objects. Cache closure by the support
   of relevant EDB predicates, not irrelevant message multiplicities.
2. Compile predicate dependencies and strongly connected components once.
   Evaluate static and independent nonrecursive relations once where sound;
   use semi-naive fixed-point evaluation for recursion. Recompute affected
   strata/SCCs on deletion first; incremental deletion with alternate proofs
   requires separate correctness tests.
3. Index by bound argument positions, not just predicate/arity, and plan joins
   around selective bound terms. Avoid repeatedly formatting atoms into text
   for matching order; preserve existing canonical menu/arbitration order or
   explicitly version its change and update replay fixtures.
4. Precompute each transition's resource demand and maintain eligibility
   incrementally. The current maximal_batch repeatedly rebuilds a Counter for
   each surviving candidate and scans all candidates after every selection.
   Keep the selector's eligible-option order and semantics, including seeded
   choices, rather than silently switching to a random permutation.
5. Optimize allocation and copies only after profiling the above: immutable
   snapshot sharing, support/multiplicity deltas, and history pruning where
   scenario semantics permit. The ring workload suggests message routing is
   not the first target; native code, SQLite and real threads are premature.

No engine optimization is included in this benchmark commit. These priorities
are based on measured profiles, not measured speedups from a new engine.
