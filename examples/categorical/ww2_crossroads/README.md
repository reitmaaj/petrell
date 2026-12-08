# Crossroads, 1944

A fictional WWII-themed abstract boardgame about operational command.
Eight formations act on a 15-sector graph. Orders persist across activations.

    python -m petrell.categorical examples/categorical/ww2_crossroads/game.json \
        --human allied --coalesce --rounds 120 --presentation llm

Use --human german for the other side. One operational cycle includes both
commanders and eight formation activations. Issue, replace or cancel one
order, or explicitly wait. Formations choose admitted local actions
autonomously. There are twelve cycles at most.

## Intelligence

Authoritative formation position, cohesion, orders, destination, mission
status, obstruction and preparation are hidden. Shared side reports give
the commander and their subordinate agents full own-side information.
An enemy contact is current only when an effective friendly formation can
observe it on the abstract board: own/adjacent sectors, with a larger
two-link observation radius for reconnaissance. Enemy position, cohesion
and preparation are remembered after contact is lost, with a last-seen
cycle and explicit contact flag. Never-seen reports say unknown. Enemy
orders, destinations, mission states, obstruction and rally history are
never reported. Unit identities/types, map, scheduler and cycle are public
scenario data. Reports update after each primitive transition.

Guards and preference rankings use only the acting agent's reports or
public scenario data; authoritative information resolves outcomes.
Own-side records are shared only with that side. The final adjudication
is public, but actual objective ownership is not exported during play.

## Orders

Advance to an objective; defend here; withdraw to the rear; cancel; wait.
Movement continues over admissible graph links, with one activation per
formation per cycle. A movement mission completes at its destination,
fails after two consecutive blocked activations, or ends on rout.
Defence persists until changed, cancelled or the unit routs. Inactive
shaken formations may rally once. Abstract combat compares cohesion,
terrain, support and preparation; no weapon or casualty simulation.

At dusk, holding two of the three objectives (village, bridge, station)
wins; an army with fewer than two effective formations breaks early.

## Replay

    python -m petrell.categorical examples/categorical/ww2_crossroads/game.json \
        --runthrough examples/categorical/ww2_crossroads/runthroughs/standing_orders.json \
        --human allied --presentation symbolic

The replay's assertions are checked in the acting agent's own view.
With --human allied or --human german the displayed trace uses only
that viewer's reports and permitted events. Without a single selected
human the replay is an explicit multi-perspective debugging trace.

This is deterministic abstract visibility and immediate shared intelligence,
not uncertain identification, communications delay, or a full belief-state
strategy solver. Perfect-information strategic analysis remains a trusted
offline tool, not the deployed autonomous policy.

The checked fog-of-war replay contains 120 activations and ends with draw. An independent specification evaluator checked typed expressions, visibility, refresh, enabled outcomes, invariants, and report/event privacy across this trace. The native regression suite still needs to run locally.
