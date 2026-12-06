# Optimized Python engine

This pass preserves PMR multiset semantics, positive Horn least fixed points,
network barrier semantics, canonical option order and the existing greedy
arbitration policy. No changes to the game language, recorded choices or
benchmark workloads. No new dependencies.

## Implemented

- A per-component Evaluator owns the latest Snapshot and caches one result
  per dependency group. Immutable relation supports are shared when unchanged.
  Enumeration, guard validation and application reuse that pre-state.
- Compile IDB strongly connected components (SCCs) in dependency-first order.
  Reuse a group if the identities of all external input relations match.
  A change in multiplicity alone does not invalidate set-valued Horn views.
  If a recomputation produces the same output, preserve its relation identity
  so downstream SCCs do not recompute. Affected groups recompute from scratch
  on either insertion or deletion; this deliberately avoids unsound deletion
  support counts in recursive programs.
- Semi-naive recursion anchors each recursive body occurrence at newly
  discovered facts. Scratch relations maintain indexes as their support grows;
  final relations freeze before publication.
- Lazy indexes on bound argument positions eliminate full relation scans when
  constants or previously bound variables restrict candidates. Horn matching
  does not sort rows; PMR matching keeps the original canonical ordering.
  Backtracking mutates one binding with an undo trail. One resource counter
  is reused across successive rule enumerations in a snapshot.
- Batch arbitration computes resource demands once and indexes dependents
  by required multiplicity. Each resource's threshold list is consumed
  monotonically; incompatible candidates drop out without rescanning all
  candidates. The default first selector avoids materializing menus at all.
  Custom selectors still receive the identical ordered eligible tuple on
  every choice, so a custom policy may still impose quadratic total menu size.
- Network snapshots share untouched counters internally. Only writes and
  inbox delivery allocate new counters. Public state inspection and selector
  inputs remain copies. The internal identity fast path relies on this
  ownership invariant. Cache correctness survives rollback because every
  evaluation checks the actual input snapshot. Outgoing message extraction
  visits only produced send atoms, since the transport removes all sends
  after each local rewrite.

## End-to-end results

CPython 3.13.5, same Linux container environment as the original baseline in
README.md. Three serial repetitions per case; all 33 final runs passed the
original correctness checks. Compare historical baseline commit 218113a
with this pass. The measured unit is the same in both runs. Times are wall
clock; the host is shared, so the results do not constitute hard latency
bounds. No memory measurements or actual distributed execution.

| Case | Baseline total ms | Optimized total ms | Baseline median unit ms | Optimized median unit ms |
| --- | ---: | ---: | ---: | ---: |
| observatory | 36.8 | 13.65 | 3.04 | 0.830 |
| melee | 8518.1 | 385.64 | 665.38 | 26.262 |
| transit-16 | 42.2 | 7.01 | 10.45 | 1.518 |
| transit-32 | 174.7 | 10.85 | 43.53 | 2.439 |
| transit-64 | 959.4 | 21.33 | 234.22 | 4.963 |
| transit-long | 885.9 | 9.76 | 221.57 | 2.146 |
| transit-busy | 68.6 | 18.43 | 16.90 | 4.113 |
| relay-8 | 20.9 | 12.38 | 5.00 | 2.763 |
| relay-32 | 228.7 | 97.24 | 53.79 | 22.405 |
| relay-wide | 77.1 | 55.86 | 17.99 | 12.394 |
| relay-busy | 57.5 | 25.14 | 13.10 | 5.694 |

The melee median round is about 25 times faster, and transit-64 about 47
times faster. The observed largest melee round sample was 91.65 ms, so the
median target of 50 ms has been met, not a worst-case target. Scratch
incremental indexes also improved a separate 512-site, 32-client transit
run from about 66 to 54 ms median whole-case time compared with the
already optimized version without scratch indexes.

The full 45-test suite passed, including five new differential/cache tests.
100 changing recursive graph states are compared against a copy of the old
naive closure and canonical matcher; 200 randomized arbitration cases compare
batches and every custom selector menu against the old algorithm. Tests cover
alternate proofs, repeated variables, multiplicity, stale guards and rollback.

## Further optimization plan

Do not replace Python, introduce an external database or use threads yet.
Measure both time and memory on larger simulations before further changes.

1. Compile matching instructions once: assign dense variable slots and
   precompute bound argument masks, constant checks, repeated-variable
   equality tests and RHS substitution templates. This removes repeated
   pattern interpretation, dictionary hashing and term-type tests in joins.
   Preserve exact original PMR enumeration order; Horn rules can use a
   cost-based order independently. Re-run all differential tests.
2. Investigate lazy ordered relation/index maintenance using actual support
   deltas. The current snapshot builds a support map by scanning the
   multiset; unchanged relations then reuse indexes. Incremental updates
   can avoid scanning large states with small changes. Preserve canonical
   string order (including arbitrary-size integers and JSON strings).
   Benchmark long histories and mostly static large maps, with peak RSS.
3. Improve representation only after measuring allocation: intern predicate
   signatures or terms locally; consider compact immutable atom structures
   compatible with Python 3.9. Avoid unbounded global interning/caches.
   Keep external Atom/Transition API intact. Use memory and throughput
   benchmarks to justify changes.
4. For many local waves, consider addition-only incremental evaluation across
   snapshots. Deletion of a base fact in a recursive SCC requires a sound
   rederivation algorithm (e.g. delete/rederive); do not just decrement
   recursive support counts. Start with monotone addition-only programs and
   retain the full-SCC recomputation fallback. Test cycles, multiple proofs,
   insertions and deletions against naive LFP.
5. For large numbers of components, avoid eagerly materializing a complete
   default channel graph; use an implicit full-mesh route predicate. Share
   immutable compiled rule plans across components using identical documents.
   Optimize barrier bookkeeping proportional to active nodes and recipients
   if wide mostly-idle networks justify it. Existing public channels
   semantics and copy isolation need explicit compatibility tests.
6. For huge batches, custom selectors still require complete ordered tuples
   of eligible transitions. Add an optional indexed eligible-menu interface
   only if measurements justify the API extension, preserving the legacy
   selector contract. The default first selector already uses the
   threshold-indexed arbitration algorithm.

A per-rule transition-cache prototype was evaluated and rejected for now:
maintaining input multiplicity keys and cached ground transitions slightly
increased measured melee and relay times. The final implementation caches
only the whole snapshot's option tuple, not individual rule results.

Before each next stage, add workload cases with longer histories, a dense
recursive graph, highly contended batches and mostly idle large networks.
Use profiling and peak-memory measurements; retain improvements only if
correctness and end-to-end benefit survive.
