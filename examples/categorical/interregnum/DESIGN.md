# Phase 0/1 design and gates

## Representation
Use nominal finite types and total functions; no game-specific execution
code. Directed roads are a span with a closed sentinel for absent exits.
Each region has at most six static direction slots; a travel rule binds
a direction, not the global road set. This keeps all four configurations
inside the current 100000-cell compiler budget. Factions are affiliations
only until the political phase.

All declarations are statically composed. The world module supplies types,
tables and initial state; the calendar, geography, economy and personal
modules declare transitions and explicit typed imports. Modules do not
own separate state stores. Resources live in one Agent x Commodity table.

## Schedule and economy
At day d, each settlement acts once, then each person and formation;
weekly institutions act on d mod 7 == 6; the calendar acts last. Calendar
increments day and selects the first actor of the new schedule. Every
ordinary decision advances the controller. The horizon is a public
terminal condition. The daily settlement command has four admissible
labour/ration combinations even when the settlement is empty. Preferences
favour full subsistence, farming below a grain reserve and workshop output
when reserves suffice. Individuals can travel, forage, donate or rest;
the simple phase-one NPC policy prefers relief to hunger, then foraging
below a personal reserve, then rest. There is no general objective planner.

Quantity arithmetic is generated as total FinSet tables. q_store explicitly
limits storage; grain/craft curtailment records the difference between
potential and actual stored increment. q_remove is a total truncated
difference used only where its second argument is bounded by the first
(consumption by min; donation by guard; recorded differences by monotonic
storage). Independent tests inspect all transfers and sources/sinks using
ordinary integer accounting. No oracle participates in admission.

## Acceptance and subsequent increments
- The compiler accepts all four configurations with the ordinary cell limit.
- A seven-day miniature run completes exactly one scheduled activation
  per due agent per day and one calendar advance per day.
- A checked replay exercises the daily economy, a personal transfer,
  travel and the calendar; a second branch can choose reduced rations.
- Every commodity delta reconciles to actual production/consumption or
  zero for internal transfers. Chronic crop failure measurably changes
  population and hunger relative to an otherwise identical world.
- Headless benchmark reports time, admitted options, inference work and
  retained history; report unknown/exhausted budgets rather than claiming
  a complete proof of the world.

Phase 2 adds advertised offers, money, trade, cargo missions, transport
and positive recursive connectivity (then native indexed evaluation).
Phase 3 adds actual military supply, recruitment, movement, combat and
siege. Phase 4 adds political institutions, contracts, recognition and
accession. Phase 5 adds persistent objectives, information and recovery.
Phase 6 integrates counterfactual tests, scaling and richer presentation.
Sparse observation, arithmetic morphisms and history retention should be
motivated by measured deficiencies. No full-world exhaustive proof is
claimed for phase one.
