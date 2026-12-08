# Catalaunian Plains, 451

A deliberately balanced fictionalization of the encounter between the
coalitions of Flavius Aetius and Attila. The surviving accounts place
importance on a ridge, but the precise battlefield, deployments and
strengths are disputed. The hex map and matching abstract formations
are game-design choices, not a reconstruction.

    python -m petrell.categorical examples/categorical/catalaunian_plains/game.json \
        --human aetius --coalesce --map --rounds 140 --presentation llm

Use --human attila for the other coalition.

## Map

The map declaration uses seven rows of nine axial hex cells, with terrain
symbols, movement costs, heights, named sectors, objectives and orderable
cells. The map compiler derives adjacency, weighted destination distances
and sensor ranges. No game-specific Python or manually authored adjacency
matrices. Costs guide movement choices, not elapsed activation duration;
each formation gets one activation per cycle. Observation uses graph
radius, not physical line-of-sight ray tracing. The ASCII map shows current
and last-known contacts only.

Three crest sectors form the objectives, two camps anchor the opposing
sides, and woods, slopes and marshes alter traversal. The layout and
initial deployment are invariant under 180-degree rotation with side
exchange. There are six formations per side: two foot, two cavalry, one
scout, one bow formation. All start steady. Their historical names are
flavor; the class-affinity table is shared. Aetius acts first each cycle,
so equal material is not a proof of equal winning chances.

Standing orders, autonomous movement, persistent missions, and shared
side intelligence use the existing categorical engine. The command menu
covers named operational sectors, not every hex. Retreat returns to camp.
Ten cycles of fourteen activations each; at dusk control two crest
objectives to win, or break the opponent's line early. No true historical
casualty, army-size or weapon simulation.

Historical background: Simon MacDowall, “The Battle of Catalaunians Plains”,
Osprey Publishing, 2022,
https://www.ospreypublishing.com/us/osprey-blog/2022/the-battle-of-catalaunians-plains/

## Checked runthrough

    python -m petrell.categorical examples/categorical/catalaunian_plains/game.json \
        --runthrough examples/categorical/catalaunian_plains/runthroughs/ridge_battle.json \
        --human aetius --presentation symbolic

The 140-activation runthrough delegates all subordinate and
Attila decisions to the declared autonomous preferences. It terminates with
battle_result=aetius. The independent evaluator checked
the full trace, invariants, visibility, and the map's rotational symmetry.
Native Python/FFI regression tests remain to be run locally. Exhaustive
state-space verification is not claimed.
