# Ashford

A data-only categorical adventure. No quest instances or ordered story
steps occur in the game specification. The engine derives quest(person,
kind) from present conditions, remedies and work requirements.

The ferryman's wound and miller's hunger initially produce two needs.
Healing the ferryman reveals a timber requirement that did not previously
exist. Delivering timber restores ordinary passage across the river.
Swimming is possible earlier, but a wound creates a new need for the
traveller through exactly the same remedy relation. Supplies are finite;
collecting and consuming each item changes its unique stock status.
Promises are persistent, optional commitments; satisfying the need clears
the corresponding promise. Recovery can happen in either order.

Run from the repository root:

    python -m petrell.categorical examples/categorical/ashford/game.json --presentation llm

Replay a safe approach:

    python -m petrell.categorical examples/categorical/ashford/game.json \
        --runthrough examples/categorical/ashford/runthroughs/repair_first.json \
        --presentation symbolic

Replay a different story:

    python -m petrell.categorical examples/categorical/ashford/game.json \
        --runthrough examples/categorical/ashford/runthroughs/risky_crossing.json \
        --presentation symbolic

Use --presentation llm for narrative rendering of the checked runthrough.
Scripts select names and typed arguments, not option numbers; each command
must occur in the current inferred menu. Expected facts and outcome names
are assertions, not state changes.

This example models residents as reactive world entities rather than
autonomous decision-makers. It has finite supplies, not a replenishing
economy. Repeated risky crossings may exhaust medicine and make restoration
unreachable. The exhaustive invariant verifier can exceed its default
valuation budget; replay assertions and runtime invariant checks are
not a proof over all valuations.
