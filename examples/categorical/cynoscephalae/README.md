# Cynoscephalae (197 BCE)

A stylized ancient battle game, inspired by the Roman–Macedonian clash at
Cynoscephalae. The 11-zone board, formations and combat parameters are
invented abstractions, not a reconstruction of the historical engagement.

    python -m petrell.categorical examples/categorical/cynoscephalae/game.json \
        --human rome --rounds 36 --seed 7 --presentation llm

Play Macedon instead with --human macedon. Use --presentation symbolic
for exact command identities. Each commander issues one order on their
turn. The opponent chooses from the inferred menu using declarative
preferences, not a game-specific Python policy.

## Battlefield

The two camps connect to their respective three approach zones. Between
the approaches sit west_ridge, saddle and east_ravine; lateral and diagonal
links allow several routes. The exact undirected graph appears as route
facts. No effective units can share a zone. Routed units no longer block
movement.

Four abstract formations per army include Roman legionary formations,
light troops and cavalry; Macedon fields two phalanxes, light troops and
cavalry. Terrain affinity, adjacent supporting formations, current
cohesion, bracing and the defender's elevation contribute to combat scores.
A stronger attacker shakes or routs the defender, a stronger defender
repulses the attacker, and equal scores cost both cohesion. The outcome
is deterministic for a given state. Combat does not automatically advance
the attacker. Rallying a shaken formation is possible once, away from
an adjacent active enemy. A hold always advances the clock.

A commander wins on taking the enemy camp or breaking the enemy line
(fewer than two active formations). Simultaneous victory conditions mean
mutual collapse. Otherwise dusk at tick 36 ends an inconclusive engagement.
This is a finite perfect-information game: no casualty simulation,
hidden orders, historical deployment, or real-time scheduling.

## Checked runthrough

    python -m petrell.categorical examples/categorical/cynoscephalae/game.json \
        --runthrough examples/categorical/cynoscephalae/runthroughs/roman_victory.json \
        --presentation symbolic

The 11-command runthrough names Roman commands but lets
the Macedonian commander choose autonomously using the very same policy as
interactive play. It asserts the outcomes, turn clock, important position
and cohesion changes, and final Roman victory. Replace symbolic with llm
for narrative rendering. The Roman orders were obtained with a bounded
independent search over this abstract game's rules; they are not historical
orders. The independent model replayed the declared semantics, but the
actual Python/native test suite must still be run locally.

The global valuation space is too large for the default exhaustive static
verifier. The compiler checks nominal types and observation-safe guards
and preferences; the engine checks the declared invariants at every
execution. Bounded exploration is not an exhaustive proof.
