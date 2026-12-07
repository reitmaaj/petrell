# Crossroads, 1944

A fictional WWII-era boardgame about operational command, not a reconstruction
of a real battle. Eight abstract formations act on a 15-zone graph containing
woods, open ground, a hill, a village, bridge and station. No weapon, casualty,
or real-world terrain model is implied.

    python -m petrell.categorical examples/categorical/ww2_crossroads/game.json \
        --human allied --coalesce --rounds 120 --presentation llm

Use --human german to command the other side. One operational cycle includes
both commanders and eight alternating formation activations. Each commander
can issue or replace one order, cancel an order, or leave all orders unchanged.
The human never chooses the next movement of a subordinate. --coalesce combines
the intervening visible actions into one dispatch and the next commander menu.
The primitive-step budget of 120 covers twelve ten-activation cycles.
Select the explicit wait command to advance time without changing orders
(the legacy numeric pass can end a controlled-turn session).

## Standing orders

- advance_to: advance toward a specified sector, automatically engaging
  opposition that blocks progress. Complete when reaching the destination.
- defend_here: prepare and maintain a defence of the current sector;
  this remains active until replaced, cancelled or the unit routs.
- withdraw_to_rear: move toward the army's rear; do not initiate contact.
  Complete on arrival.
- cancel_order: end a mission without inventing a movement.
- wait: preserve all existing orders while the autonomous cycle proceeds.

Each formation is a separate Agent with a controller slot; its unit identity
is linked by an immutable table. It reads its own persistent mission state,
chooses from currently admissible local decisions by declarative preferences,
and commits one generating morphism. Movement follows decreasing graph distance
to the destination, never a preprogrammed path; competing formations can block
a sector. Two consecutive activations without an admissible progress step
fail a travelling mission. A rout fails any active mission immediately, even
if the loss occurs on another formation's activation. Completed or cancelled
missions never move autonomously. Shaken inactive units may rally once when
unthreatened. Active defence remains in place and entrenches when needed.

Combat uses abstract cohesion grades, terrain affinity, local support and
entrenchment; losing cohesion twice routes a formation. There are no
individual casualties, ammunition, weapon specifications, or physical
combat calculations. Units do not share effective occupancy; routed units
do not block sectors. The commander can inspect all positions and orders:
this version has no fog of war, communication delays, or hidden opponent
intentions.

At dusk (cycle 12), holding two of the three objectives (village, bridge,
station) wins. An army with fewer than two effective units breaks early.
If both victory predicates hold or neither holds, the result is inconclusive.

## Runthrough

    python -m petrell.categorical examples/categorical/ww2_crossroads/game.json \
        --runthrough examples/categorical/ww2_crossroads/runthroughs/standing_orders.json \
        --presentation symbolic

The 120-activation checked runthrough issues named Allied
commander orders, including keeping orders unchanged, and delegates every
opposing commander and subordinate activation to the engine's autonomous
policy. The independent evaluator reached inconclusive.
The script asserts the turn, clock and observed mission/order/cohesion/position
changes. It is not a scripted sequence of subordinate movements.

The native tests must still be run locally. Exhaustive global-state
verification is impractical for this example at the default finite budget.
The engine checks each execution against the declared invariants.
