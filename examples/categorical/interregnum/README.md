# The Interregnum — phases 0 through 2

A living finite kingdom. The living-world increment implements geography, scheduling,
seasonal production, rationing, storage, hunger, demographic loss,
personal travel, foraging and relief transfers. Phase 2 adds market quotes, conserved coins, cargo missions and dynamic shortest routes. Military operations, political succession and general strategic goals remain later increments. The other agents have explicit idle activations.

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

    make bench-interregnum SIZE=miniature DAYS=7
    make bench-interregnum SIZE=standard DAYS=30
    make bench-interregnum SIZE=standard DAYS=360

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

## Commerce and logistics (phase 2, default)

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
