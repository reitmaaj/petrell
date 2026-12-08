# The Interregnum — phases 0 through 5

A living finite kingdom. The living-world increment implements geography, scheduling,
seasonal production, rationing, storage, hunger, demographic loss,
personal travel, foraging and relief transfers. Phase 2 adds market quotes, conserved coins, cargo missions and dynamic shortest routes. Phase 3 adds resource-mediated warfare. Phase 4 adds political institutions, recognition, treaties, taxation, funded commissions and contested succession. Phase 5 adds persistent private mandates, reconnaissance, time-stamped reports and uncertain military and market outcomes. General search-based planning remains outside the current model.

Generate a checked ordinary categorical specification from static data:

    python -m examples.categorical.interregnum.generate --size standard --days 30 --output examples/categorical/interregnum/generated/game.json

Play as Highcourt or an individual:

    python -m petrell.categorical examples/categorical/interregnum/generated/game.json --human town_highcourt --coalesce --rounds 200 --presentation symbolic
    python -m petrell.categorical examples/categorical/interregnum/generated/game.json --human alden --coalesce --rounds 200 --presentation llm --context examples/categorical/interregnum/presentation.txt

The same declaration modules are used for each world size. The generator
constructs only finite domains, static topology, calendar tables and
initial state. It invokes the normal compiler before writing JSON.
No scenario Python runs during play or determines any action or outcome.

Use --failed-harvest highcourt to set a chronic crop failure in one
settlement, with all other initial conditions unchanged. --seed controls
static placement and terrain; the engine's --seed controls outcome and
policy randomness separately.

The phase-one world uses six abstract commodities and inventories 0..63,
population groups 0..8, hunger 0..3. The year has four 90-day seasons;
a day advances only after its declared schedule. Towns, people and
companies activate daily; other institutions activate on weekday 6.
Town and calendar activations cannot be skipped by an idle command.
The public controller and ordinary outcome effects implement the schedule.
All phase-one information is public; no fog of war yet.

Settlement production and consumption are one simultaneous atomic outcome.
Potential production exceeding capacity is explicitly curtailed; only the
actual stored increment counts as produced. Rations are bounded by available
food; inadequate consumption raises hunger. At maximum prior hunger,
another inadequate day reduces population by one, down to zero. A fully
fed day reduces hunger. Zero population cannot produce. Workshop output
uses the town's non-grain specialty. Donations transfer one existing
grain lot, and foraging is a distinct natural source. No resources are
silently created by transfer or wrapped around the finite quantity domain.
The last grain/craft production, consumption and curtailment fields are
per-settlement last-activation records, not aggregate accounting ledgers.

Headless benchmark:

    make bench-interregnum SIZE=miniature DAYS=7 PHASE=3
    make bench-interregnum SIZE=standard DAYS=30 PHASE=3
    make bench-interregnum SIZE=standard DAYS=360 PHASE=3

Do not start a long large/stress run without inspecting RSS. The native
free category retains semantic history. This increment measures that
cost rather than silently discarding execution paths.

A checked seven-activation replay uses the miniature world's first day:

    make interregnum SIZE=miniature DAYS=7 PHASE=1
    python -m petrell.categorical build/interregnum/miniature-7-p1.json --runthrough examples/categorical/interregnum/runthroughs/first_day.json --human alden --presentation symbolic

The independent accounting oracle lives in tests. Phase 2's checked trade replay:

    make interregnum SIZE=miniature DAYS=7 PHASE=2 FAILED_HARVEST=greyhaven
    python -m petrell.categorical build/interregnum/miniature-7-p2.json --runthrough examples/categorical/interregnum/runthroughs/first_trade.json --human alden --presentation symbolic
See DESIGN.md for acceptance criteria and remaining phases.

## Commerce and logistics (phase 2)

Markets stand ready to sell or buy lots of two commodity units, subject
to inventory, space, coin balance and capacity. The current public stock
determines the ask (2, 4, 6 or 8 coins); the bid is one coin lower. The
market_offer and market_bid relations advertise feasible lots. Local
quotes are zero (absent) away from settlements.
A merchant has a specialization and at most one cargo mission; cargo is
separate from personal stock, so donations cannot consume cargo. Purchase
and sale are separate atomic, resource- and coin-conserving transactions
at the corresponding settlement. Sale prices can change in transit.
No coins are minted or destroyed. No credit, wages or market clearing yet.

Merchants seek affordable sources with a potentially profitable reachable
destination, buy a lot, follow decreasing dynamic shortest-path ranks,
sell or redirect cargo when a destination becomes unsuitable. A delivery
can sell at a loss rather than retain cargo indefinitely; if no buyer is
reachable and solvent, the cargo remains on the merchant. Ties use the
existing deterministic preference policy. Personal actions remain
admissible but the trade policy ranks active mission steps higher.
Institution agents can open or close their local directed roads;
autonomous institutions prefer to rest. No arbitrary road teleportation.

    make bench-interregnum SIZE=standard DAYS=30 PHASE=2
    make bench-interregnum SIZE=standard DAYS=360 PHASE=2
    make bench-interregnum SIZE=standard DAYS=360 PHASE=1

Phase 1 retains the original rule set and benchmark workload for comparing
history-index performance. Phase 2 adds the bounded money tables and the
generic native shortest-rank declaration. The path solver shares one
topology across all settlements, uses O(Road + Settlement*Region) storage,
and reuses the result on ordinary transactions. The CLI accepts repeatable
--closed-road flags on the generator; make accepts CLOSED_ROAD with
space-separated directed road IDs. The missing-road sentinel cannot open.

    make interregnum SIZE=standard DAYS=360 PHASE=2
    python -m petrell.categorical build/interregnum/standard-360-p2.json --human alden --coalesce --rounds 1000 --presentation symbolic

## Validation and history baseline

Run the native tests at the exact revision pinned in bindings/cat89/cat89/_build.py,
then rebuild the binding and run the complete categorical regression suite.
Use PHASE=1, WORLD_SEED=7, SEED=7 and OPT=-O3 to compare with the
original 19,641-activation standard-year baseline at 971988f.
The final semantic digest must remain identical:
a06d1c74459070c06c4d709ae63b7ff6aacb5022b2c356a437d4c7a5eb5df0e3.
The history-index change does not drop vertices or edges.
Phase 2 performance is a separate workload, not a before/after comparison.

## Warfare (phase 3)

Companies are ordinary scheduled agents with strength (population groups),
cohesion, existing stock and money, and a persistent garrison, assault or
withdrawal order. The formation domain is a compact index into Agent,
not a separate runtime architecture. A military activation always
consumes available grain up to ceil(pre-action strength/2), including
ordering, recruitment and wages. A shortfall lowers cohesion; another
shortfall at zero cohesion removes one group into an unmodelled deserted
population sink, explicitly recorded for that activation. Weekly wages
transfer one coin to the home settlement's household economy; an unpaid
weekly activation lowers cohesion. Camp recovers cohesion when fed and
not unpaid. Every company can camp, even when disbanded.

Recruitment at an uncontested controlled home settlement transfers one
civilian group to the company (up to three under current doctrine).
Demobilization reverses that transfer subject to civilian capacity.
Companies can buy six grain lots for three coins, requisition six
without payment, purchase two iron for two coins, or receive a four-coin
home stipend. Capacity and solvency guards prevent arithmetic truncation
of transfers. Initial troops, equipment and treasuries are scenario
endowments. Civilian production, trade, and the same settlement stocks
supply all subsequent military resources. There are no independent
military supply scores. Merchants transport cargo to markets and armies
draw from those stocks; direct convoy contracts remain future work.

An assault selects a hostile settlement. Movement follows decreasing
open-road ranks. Enemy companies at the same region may engage;
both expend up to one iron (the attacker must possess one), and
one losing troop group becomes a casualty. The attacker's strength
and, on ties, cohesion determine weighted 3:1, 1:1 or 1:3 outcomes.
Battles are abstract, not tactical simulations. When an active
hostile company under assault orders is present, grain production
is reduced by two and workshop production by one (floored at zero).
An uncontested assault can spend iron to reduce fortification by one
and close a selected outgoing directed road. Once fortification is zero,
an uncontested assault may occupy the settlement. Occupation changes
control, not local allegiance. A company can reopen a closed road at
a controlled settlement. Existing merchants use the changed path ranks.
In phase 3 the calendar removes the ordinary rest command for formations
to prevent bypassing ration accounting; the economy module declares the
siege production modifiers. All other agents retain their earlier rules.

    make bench-interregnum SIZE=miniature DAYS=14 PHASE=3
    make bench-interregnum SIZE=standard DAYS=30 PHASE=3
    make bench-interregnum SIZE=large DAYS=30 PHASE=3
    make bench-interregnum SIZE=stress DAYS=7 PHASE=3

    make interregnum SIZE=standard DAYS=360 PHASE=3
    python -m petrell.categorical build/interregnum/standard-360-p3.json --human company_001 --coalesce --rounds 1000 --presentation symbolic

Existing PHASE=1, PHASE=2 and PHASE=3 benchmarks remain independently selectable.
The military regression oracle checks per-agent stock and money, cargo,
population transfers, losses, rations, siege production, route detours,
and branch-safe native path updates. Initial state fixtures exercise
specific military situations without bypassing admission or resolution.
No game-specific Python executes during play.

## Political institutions (phase 4)

Each faction has an autonomous council, scheduled weekly after ordinary
institutions. The council holds its own existing Money balance and a
persistent settlement objective. Council identity is distinct from the
settlement at which it is located. One council and eight initially
endowed coins per faction are added only in phase 4.

Three independent political relations matter:
- allegiance: the settlement's original faction or a company's affiliation;
- control: the current territorial power;
- recognition: the authority accepted by the settlement.

Recognition does not automatically follow conquest. A weekly settlement
activation remits two coins to its controller's council only if that
controller is recognized, grievance is below three, the settlement is
populated and not besieged, and the payer retains at least eight coins.
Capacity constraints also apply. No coins are created. Tax_paid records
the latest town activation, not cumulative revenue. A town can instead
recognize its controller or reclaim self-rule, while still producing and
consuming its daily resources; those choices pay no tax that activation.

Hunger and siege increase grievance, as do requisition and occupation.
A fed, unbesieged settlement reduces grievance by one on the weekly
activation. A council can spend four coins on relief at a controlled
settlement, reducing grievance even without prior recognition. The
transfer represents abstract monetary assistance, not delivered grain.
Recognition requires low grievance and no siege. A sufficiently populous
settlement at maximum grievance can reclaim control for its original
allegiance if the current controller has no active local company.
This is a local political withdrawal of control, not a simulated uprising
with combat casualties.

A peace offer changes no hostility by itself. Acceptance installs both
directions of a bilateral pact atomically. Breaking the pact restores
hostility. Military attack, siege, occupation and assault admission use
the hostile predicate rather than raw allegiance inequality. A treaty
can end the siege production penalty and release active commissions.
Allies retain distinct territory and treasuries; no transitive alliance
closure or shared resource pool is assumed.

A council chooses a standing hostile settlement objective and offers a
commission to one affiliated active formation at a time per activation.
The company's offer/active/none state records a persistent commitment.
An offer itself transfers no money. Acceptance rechecks funds, capacity,
hostility and reachability, transfers six coins and sets the assault
objective. Fulfilment at the controlled target improves service standing.
Default lowers standing; a treaty can release an incompatible obligation
without a default. A council may cancel an obsolete or unfunded offer.
The prepaid grant is not refunded; no legal enforcement or escrow is
modeled. A council can separately subsidize a cash-poor active company.
A destroyed home company can reconstitute by transferring a civilian group
and four local grain lots, without creating either resource.

Each council has one endorsement ballot. The vote tally changes by one
on each side of an endorsement change. A credible claimant must control
and enjoy recognition from at least one populated settlement. Strict
majority support and credibility permit accession when the crown is
vacant. Loss of either permits a council to declare it vacant again.
The stored sovereign value is meaningful only while crown_vacant is false.
Recognizing a local controller and endorsing a crown claimant are
different processes. A seated ruler receives dues from solvent endorsing
councils and can subsidize poorer supporters. These weekly actions
compete with diplomacy, relief and military patronage. No genealogy,
individual monarch lifespan, general legal code or compulsory debt
collection is modeled. A council's preference weights choose among the
actual admissible actions; succession is not a scripted event.

The phase-4 configurations contain 11, 68, 200 and 588 agents. Each
council adds one activation per completed seven-day week; previous phases
keep their original schedules. The largest rule domain is Agent x
Formation (84,672 bindings in stress). Selecting a council objective
separately from offering a commission avoids a three-way Cartesian
product. All politics runs through ordinary typed declarations; no new
runtime or native binding is required.

    make bench-interregnum SIZE=miniature DAYS=28 PHASE=4
    make bench-interregnum SIZE=standard DAYS=30 PHASE=4
    make bench-interregnum SIZE=standard DAYS=360 PHASE=4
    make bench-interregnum SIZE=large DAYS=30 PHASE=4
    make bench-interregnum SIZE=stress DAYS=7 PHASE=4

    make interregnum SIZE=standard DAYS=360 PHASE=4
    python -m petrell.categorical build/interregnum/standard-360-p4.json --human council_crown --coalesce --rounds 1000 --presentation symbolic

Use --presentation llm and --context examples/categorical/interregnum/presentation.txt
for prose rendering. The council acts weekly, not daily. Playing a town
or a company exposes the other sides of the same political system.

## Intentional agency and intelligence (phase 5, default)

Phase 5 changes the information boundary and adds declarative multi-turn
coordination. All changes are confined to the static world generator
and ordinary declaration modules; the evaluator, scheduler and native
binding remain unchanged. The earlier phases retain their declarations.

Councils maintain a private mandate: consolidate, campaign or legitimize.
Changing mandate takes a scheduled institutional action. Fiscal capacity,
civilian grievance, contested recognition and viable objectives influence
the autonomous mandate choice. A mandate reweights admissible relief,
diplomacy, patronage, commissions and political endorsement actions;
it does not compel another agent to act. A council's public settlement
objective and the company's commission remain distinct persistent
commitments.

Reconnaissance requires a council request, a company's acceptance,
physical movement along open roads, a local scout action and a dispatch.
Requests name the council's standing target. A pending request prevents
a competing commission; the company may abandon reconnaissance, and
its council may cancel the request. Daily rations and ordinary military
constraints still apply. Dispatch is an explicit communication action
but abstracts away messenger travel. The recipient receives the
observation date, not the transmission date. A report for the same
target cannot overwrite a more recent report. The company may withdraw
after completing a reconnaissance request.

Exact fortification levels are hidden. The settlement observes its own
defences, and a company can scout a settlement at its current position.
Each agent retains one last-known fortification report and one
last-known market-access report, each with a settlement and observation
day. An unknown report is distinct from any actual level or access
status. Reports in the current or previous seven-day epoch count as
recent for policy purposes (age 0–13 days); staleness never erases their
historical contents. Scouts and dispatches are private event records.
Council requests and physical movements remain public. No live global
refresh exposes hidden conditions to remote observers.

Siege and occupation commands are attempts. Their public guards no
longer test hidden fortifications. At resolution the actual defence
level selects the outcome. A failed occupation or a siege of an already
open city consumes the ordinary daily ration, but does not create
control, damage defences or expend iron. Attempts reveal the defence
level to their actor. A settlement may repair one level of fortification
with two timber lots, while still performing its ordinary daily
production, consumption and tax calculation.

The hidden local market restriction affects merchants of hostile
factions, not all merchants. Restricting or reopening a market is a
settlement decision alongside daily subsistence. Existing market quotes,
stocks and cash remain public; the access policy itself does not.
A merchant can inspect access locally or learn it from a purchase/sale
attempt. A refusal advances the schedule but transfers neither cargo
nor money. A recent refusal lowers preferences for that market and can
make redirection admissible. Access reports are historical observations,
not guarantees. Distinguish publicly feasible prices from locally
permitted transactions.

This implements finite private beliefs and persistent local policy,
not arbitrary belief logic or search-based strategic planning. Troop
positions, strength, diplomatic relations, recognition, routes and
inventories remain public. Observers can sometimes infer hidden
conditions from public effects. Reports are truthful when observed
and can become stale; deliberate disinformation is not modeled.
Preference weights are heuristic and may produce unsuccessful missions,
oscillation or inactivity. All decisions use the same generic
observation-safe admission and weighted preference mechanism.

Phase 5 adds eleven command families (63 total), without adding agents.
The two report channels and mandate use unary Agent fields; there is
no Agent x Settlement x Day intelligence table. The largest rule domain
remains 84,672 bindings in stress.

    make bench-interregnum SIZE=miniature DAYS=90 PHASE=5
    make bench-interregnum SIZE=standard DAYS=30 PHASE=5
    make bench-interregnum SIZE=standard DAYS=360 PHASE=5
    make bench-interregnum SIZE=large DAYS=30 PHASE=5
    make bench-interregnum SIZE=stress DAYS=7 PHASE=5

    make interregnum SIZE=standard DAYS=360 PHASE=5
    python -m petrell.categorical build/interregnum/standard-360-p5.json --human council_crown --coalesce --rounds 1000 --presentation symbolic

The phase-five tests compare worlds that differ only in hidden
fortification or market access. The actor's observations, admitted
menu and autonomous choice must agree before the attempted action,
while the outcome can differ. The tests also exercise reconnaissance,
dispatch timestamps, rejection of older reports, stale intelligence,
private mandates, both timber repair paths, and an autonomous 28-day
accounting run. No binding rebuild is required.

## Phase 6: experimental validation

Phase 6A–B provides an offline experiment runner, independent accounting,
daily telemetry, transition journals, lifecycle reconstruction and
behavioural diagnostics without changing phase-5 gameplay.

See [experiments/README.md](experiments/README.md) for suite definitions,
output schemas, paired comparisons, instrumentation costs and commands.
Start with a miniature 90-day check and the smoke suite. Do not tune
preferences before examining complete longitudinal results.

## Phase 6: sustainability candidate (opt-in)

The audited phase-5 experiments identified a permanent population leak:
desertion removed soldiers without reintegrating them into society.
Phase 6 preserves the original control and adds a corrected declarative
scenario. No native engine changes are needed. Select PHASE=6 explicitly
until the candidate passes native tests and matched longitudinal evaluation.

- Desertion and voluntary release transfer one group into the catchment of
  the company's post-action position. A catchment is the nearest settlement
  by hex distance, ties resolved by settlement order. It abstracts the
  local countryside; displaced people do not teleport to their home town.
- Each town activation feeds residents, then displaced groups, from the
  actual grain stock. Unfed displaced groups accumulate aggregate hunger;
  at prior hunger three, one group dies on an unfed day. One fully fed
  group may resettle per day if the town is not besieged, civilian hunger
  is zero, capacity remains and at least two grain lots remain.
- Civilian capacity is twelve rather than eight groups per town. Initial
  endowments are unchanged; capacity is not population growth. The former
  capacity could not accommodate the initial civilian and military
  population even in peace. No births are modeled.
- Mobilization requires a live commission or reconnaissance request, or
  an actual hostile incursion or assault approach to the home town.
  Recruitment protects local civilian/displaced subsistence and requires
  a provision and monetary reserve. Peace and the absence of commitments
  favor demobilization. Starving uncommitted companies can release a group
  to a catchment instead of suffering automatic desertion.
- Campaign and reconnaissance admission budgets carried rations for the
  outward and return routes separately, plus four daily action rations.
  Early withdrawal preferences protect return supplies with a two-day
  margin. Detours, interruptions and changed conditions may still defeat
  a mission. A budget is not a guarantee of success.
- Local grain sales and military purchases/requisitions retain a daily
  resident and displaced food reserve. Public market offers and the
  sourcing/purchase guards share that constraint.
- The generator supports optional shuffled geography independently of
  phase selection. Legacy geography remains the default for matched
  controls; the shuffled mode samples distinct settlement locations and
  terrain using a seeded PRNG.

    make test-categorical
    make bench-interregnum SIZE=miniature DAYS=90 PHASE=6
    make bench-interregnum SIZE=standard DAYS=360 PHASE=6
    make experiment-interregnum SUITE=sustainability JOBS=4 EXPERIMENT_FLAGS=--no-events
    make report-interregnum SUITE=sustainability

See [experiments/README.md](experiments/README.md) for the matched annual
and geographical diversity suites. Remaining limitations include the
catchment abstraction (no migration between catchments or independent
refugee agents), finite settlement capacity, resident-first food
allocation, heuristic military policy and the absence of natural
population growth. Phase 6 is an experimental candidate, not an
established calibration.

## Read-only numerical optimization benchmark

The interregnum-optimization branch pins the combined libcat89 transition
and optimization revision 5c7fe82ea6e76f6cdbc5c12b3490fde6be930cf6. Build with an installed HiGHS:

    make binding WITH_HIGHS=1 CAT89_SOURCE=/path/to/libcat89
    make test-binding
    make bench-interregnum-optimization SIZE=standard REPEATS=10
    make bench-interregnum-optimization SIZE=miniature SNAPSHOT_ROUNDS=100
    make bench-interregnum-optimization SIZE=standard OPTIMIZATION_FLAGS=--integral

The benchmark reads a committed world snapshot, constructs a directed
minimum-cost grain-relief network from real road availability, settlement
stocks, and population, and calls the libcat89 network builder and HiGHS.
The objective minimizes unmet reserve demand before road cost. Artificial
shortage arcs report unfulfilled demand without creating grain. Reserve
days and per-road capacities are experimental assumptions, not game
rules. The benchmark reports model size, build and solve time, delivery,
shortage, and the unchanged state digest. It does not execute transfers,
replace agent decision policies, or grant in-game actors privileged
information. The existing categorical benchmarks remain unchanged.

The benchmark also supports PHASE=6 and snapshots after committed
activations. CI uses thirty repeats, compares each result against an
independent capacity/conservation/objective audit, and includes an
evolving world with a harvest failure. The reported objective and
shortage are verified for every solve. Timings distinguish construction,
first solve and subsequent solves; fresh contexts are used throughout.
