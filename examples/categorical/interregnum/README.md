# The Interregnum — phases 0 and 1

A living finite kingdom. This increment implements geography, scheduling,
seasonal production, rationing, storage, hunger, demographic loss,
personal travel, foraging and relief transfers. It deliberately does not
yet implement commerce, military operations, political succession or
strategic goals. The other agents have explicit idle activations.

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

    make interregnum SIZE=miniature DAYS=7
    python -m petrell.categorical build/interregnum/miniature-7.json --runthrough examples/categorical/interregnum/runthroughs/first_day.json --human alden --presentation symbolic

The independent accounting oracle lives in tests.
See DESIGN.md for acceptance criteria and remaining phases.
