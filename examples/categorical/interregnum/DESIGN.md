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

## Phase 2 implemented design

Use public standing stock-based bid/ask quotes and fixed two-unit lots.
Merchants have a single specialization and explicit idle/seeking/delivering
mission, destination, cargo and acquisition cost. Purchase and sale use
bounded exact guarded arithmetic and atomic opposing transfers. Commodity
inventory plus cargo and total money form the independent accounting
oracle. Route ranks are a generic read-only derived finite function with
native family-indexed least-fixed-point execution; this avoids dense
Region cubed intermediates and supplies exact shortest steps after road
changes, including detours away from static geometric distance.
Remaining limitations: no transport time beyond one edge per activation,
no dynamic lot sizing, no debt, no endogenous market-clearing process,
no ownership/authority beyond local institutional road maintenance.

## Phase 3: resource-mediated warfare

Military declarations share the existing nominal Agent domain and use
a Formation subtype index only to avoid scanning unrelated agents.
Population and strength use separate nominal bounded domains of equal
group units. Recruitment/demobilization move one group between them.
Civilian hunger deaths, military casualties and desertion are explicit
sinks; deserters do not enter another settlement automatically.

A formation's activation includes a ration transaction derived from
pre-action strength, with provisioning accounted before consumption.
Common ration, desertion and unpaid wage effects appear in every
military outcome. Only the phase-three calendar variant disallows
ordinary rest for formations. No new Petrell interpreter semantics.
A phase-three economy variant modifies existing production expressions
using the besieged predicate; it preserves ordinary resource accounting.

Control is distinct from political allegiance. Occupation is persistent
and does not imply recognition or loyalty. Fortification, road closures
and settlement productivity give warfare direct consequences for the
existing economy. Routes remain global and public: no faction-specific
access masks or fog yet. The initial strategic policy is reactive with
persistent orders; it can retreat, attack, resupply or camp, not optimize
multi-turn plans. Direct military convoy contracting, fortified-city
repair, terrain-specific battle modifiers, rebuilding disbanded units and
more sophisticated strategic coordination remain follow-up work.

Phase-three acceptance: same phase-one/phase-two workloads remain
available; every size compiles under the default budget; a formation
cannot bypass ration consumption; trade and military transfers conserve
material and money; siege reduces output, closure changes route ranks,
occupation preserves allegiance; weighted combat records a loss; actual
autonomous military actions occur. Exhaustive global verification and
large/stress performance require native execution.

## Phase 4: autonomous political institutions

Politics extends the ordinary Agent scheduler with weekly council actors.
The three authority relations (allegiance, control, recognition) remain
independent. Tax and royal dues are actual conserved monetary transfers,
not accumulated abstract influence. Company patronage is similarly
funded by a council's stock of coins. Recognition can lag occupation;
local resistance requires grievance and absence of the controller's
active garrison. Civilian political decisions retain ordinary daily
subsistence. Company political decisions retain ordinary daily rations.
Treaty status changes hostile inference, not allegiance, and therefore
changes ordinary military admission and siege production.

Crown accession requires a credible candidate and strict majority of
faction council ballots. This is a corporate office, not a dynastic
simulation. Incremental vote tallies are ordinary bounded finite fields
updated atomically; the independent regression ledger recomputes them
from the actual endorsements at every committed transition. The crown's
fiscal privileges are conditional on being seated and on the counterparty's
endorsement. Council objectives and company commissions persist across
activations; a company may default, satisfy its objective, or be released
by changed diplomacy. Funded commissions can support activity but do not
guarantee operational success.

Acceptance: all world sizes compile; no previous phase's declarations
or schedule change; taxes conserve money and follow recognition rather
than raw occupation; a peace acceptance removes previously admissible
hostilities; a commission transfers the advertised fee only upon
acceptance; the crown can gain and lose majority support; reconstitution
conserves civilian/military groups and supplies. Run the independent
accounting oracle through a full 28-day miniature schedule. Benchmark
the standard/large/stress worlds with actual native execution.

Outstanding: more sophisticated strategic planning, durable and more
general contract obligations, faction-specific trade access, economic
stabilization, information asymmetry and political actors' beliefs.
Existing weighted local preferences can produce oscillations or stagnation;
the intent is a compositional substrate, not historical realism or a
proof of long-term political equilibrium.

## Phase 5: intentional agency, reports and partial observability

The scenario adds no evaluator semantics. A private mandate is a
persistent finite field that influences preference scoring. Adoption is
a real transition, not a Python-side policy switch. Council objectives,
commissions and recon requests connect agents without identifying
their interests or collapsing them into a single planner.

The epistemic boundary separates actual hidden fortification and
market-access state from actor-local, time-stamped report fields.
Observations expose only the settlement's own defence/access state.
Commands and preferences read public facts and the acting agent's
own report or mandate. Outcome selection can read actual hidden
state. Thus two worlds with identical public and actor-local inputs
admit identical commands and rank them identically even if a given
command resolves differently. This is observation-equivalent admission,
not a claim of probabilistic secrecy against inference from public
consequences. Reports are single-slot bounded memories for each agent.
They retain observation time on transfer, and a newer report for
the same target wins over an older dispatch.

The reconnaissance lifecycle is request / accept / move / observe /
dispatch / withdraw or abandon. Existing route ranks govern motion,
and common company ration effects govern every activation. Councils
can use received intelligence in campaign preferences. Market refusals
and unsuccessful occupation attempts resolve without phantom material
transfers. Settlement policy changes preserve daily subsistence and
taxation; fortification repair consumes timber, with a separate
production-aware outcome when timber is the settlement's specialty.

Acceptance: compile all four sizes, preserve phases 1–4, compare hidden
worlds' observable facts and autonomous choices, exercise explicit
information transfer and staleness, conserve resources on failure and
repair, and audit the ordinary autonomous schedule. No new native
operations, global intelligence sweep or unbounded memory tables.
Remaining limitations: no general epistemic inference, counterfactual
planning, deception, message latency, faction-level information
sharing or comprehensive hidden world. Phase 6 should benchmark and
validate the whole system and examine longitudinal political/economic
stability across seeds before adding further mechanisms.

## Phase 6A–B: experimental validation substrate

Freeze phase 5 as the control. The experiment package observes committed
transitions through simulate(on_step=...), shares the independently
implemented integer accounting oracle with the regression tests, streams
daily samples and exact state deltas, and reconstructs state-backed
episodes. Diagnostics describe activity, flows, reversals, idle streaks,
report accuracy and completion/abandonment/censoring without turning
these into a single fitness function. The suite runner stores exact
specifications and case/seed metadata and runs independent process workers.
No runtime or phase-5 rule modification is introduced.

Six additional regression tests compare plain/instrumented semantics,
reconstruct the final digest from recorded deltas, exercise budget
cutoffs and disabled instrumentation, validate suite expansion and
held-out seeds, verify matched initial-state interventions, and trace
successful/refused trade and reversals. (See the test methods for exact
coverage.) Native execution is the acceptance gate.

Phase 6C remains the experimental campaign: execute the suites, inspect
trajectories and identify concrete deficiencies. Phase 6D calibrates
preferences only after that evidence; structural changes and gameplay
validation follow. The current generator's maximum 360-day horizon
precludes a multi-year suite without changing the model.

## Phase 6D–E: demographic and logistical correction

The phase-5 audited 90-day peace perturbation eliminated battle deaths
but lost twelve of eighteen groups to desertion. Annual standard
worlds retained a median 21.7 percent of initial population. Preserve
phase 5 and correct the ontology before further preference calibration.

In phase 6, living population is the sum of civilian population,
military strength and displaced groups. Recruitment, demobilization,
desertion, voluntary release and resettlement conserve that sum.
Only battle casualties, resident starvation and explicitly recorded
displaced starvation reduce it. The global displaced domain upper
bound is twelve per settlement plus eight per formation; with a valid
initial population below that bound, no reachable accumulation can
saturate the displacement counter. The experiment runner checks this
bound after initial-state overrides. No births occur. Refugees are
assigned to local catchments, and resident-first food allocation uses
daily stocks; political policy and defence repair alternatives retain
the same obligations.

The candidate increases civilian capacity to twelve without increasing
initial population, distinguishes actual hostile approaches from nearby
garrisons, ties recruitment to live commitments and reserves, budgets
both directed route legs, and permits timely demobilization. Scouts
can mobilize a one-group company, whereas commissions require two
groups before acceptance. A council should not assign an inactive
company that cannot provision at home. No new scheduler or evaluator
primitive is required.

The shared independent oracle verifies exact local displaced transfers,
subsistence, deaths and reintegration in addition to the prior
resource ledger. Experiments count living displaced population and
separate actual same-cargo A-B-A redirections from normal trade cycles.
Reports include counts of distinct generated specifications and
specification/engine-seed pairs, and retain separate within-phase
intervention comparisons. Legacy geography is frozen; shuffled
geography supplies additional diversity.

Native acceptance remains the next gate. Do not equate greater survival
with better gameplay: inspect mobilization, dispatches, fulfilled
commissions, territorial activity, commercial sales and actual deaths.
The initial independent scalar interpreter runs motivated adjustments
to civilian capacity and inactive reconnaissance preparation; no
longitudinal native calibration or held-out evaluation has yet occurred.
