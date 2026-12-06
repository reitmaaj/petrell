# The Stone Crossing

Two rival bands of thirty warriors contest a stone bridge across a river.
The western leader must escort a supply caravan along the road and out at
East Road. The eastern leader must capture the caravan or delay it until
round 20. Both leaders are controlled by human players.

## Play

From the repository root:

    python -m examples.bridge
    python -m examples.bridge --replay delivery
    python -m examples.bridge --replay capture

The hot-seat command interface displays the public battlefield, then prompts
for each of the eastern leader's seven orders and each of the western leader's
seven orders. Choose a numbered action. Wait is a real order, not a skipped
submission; every actor needs one order per round. Quit with q. Quitting while
entering orders aborts the entire uncommitted command round. The interface
is not a secure multiplayer client: previous choices may remain visible in
the terminal scrollback. No real-time or networking requirement.

## Battlefield

    WEST                         RIVER                         EAST

    West North --------------- North Ford ---------------- East North
      |   \                                                  /   |
      |    West Bank =========== BRIDGE =========== East Bank    |
      |   /                                                  \   |
    West South --------------- South Ford ---------------- East South
       \   |                                                |   /
        West Road                                     East Road

The main road runs West Road -- West Bank -- Bridge -- East Bank -- East
Road. Each road endpoint also connects to its north and south flank. Every
edge is bidirectional for foot troops. The two fords are wade-depth areas;
a normal squad needs two movement actions to go from one bank to the other
via a ford. A scout can dash across both edges in one action. The wagon is
restricted to the four directed main-road steps; holding a ford does not
substitute for securing the bridge. The exact graph is in scenario.py.

## Forces

Each band has six squads of five fighters and a separate leader (31 people).
Squads are represented by integer surviving strength, not sixty individually
simulated soldiers. Each leader commands all six squads and chooses one
personal order. Leaders are noncombatant command markers, not attack targets
or occupation forces. Fighters start at strength 5 and morale 3.

| Squad per band | Initial area | Special capability |
| --- | --- | --- |
| Shield 1 | Bank | Reduces each arrow impact by 1. |
| Shield 2 | Road | Same protection; reserve infantry. |
| Spear 1 | North flank | Thrust at same or adjacent area, 2–3 damage. |
| Spear 2 | South flank | Same reach and power. |
| Archer | Bank | Volley at distance up to two, 1–2 damage, three shots. |
| Scout | Road | Dash across two edges in one order. |

Every living squad can move a single edge, wait or regroup. A steady squad
(morale greater than zero) can brace or strike a co-located steady enemy for
1–2 damage depending on surviving strength. Brace reduces each hit by one,
stacking with a shield squad's arrow protection. Ranged distances use the
map graph rather than geometric line-of-sight. An archer can reload to three
shots at its own road endpoint. Casualties are permanent. Actual damage
subtracts the same amount from strength and morale, both saturating at zero.
Routed squads (zero morale, positive strength) cannot attack, brace, dash or
control territory; they can move, wait, resupply if eligible, or regroup to
recover one morale. A leader can move, wait or rally a living friendly squad
within one edge for two morale. Regroup and rally stack, capped at three.
The west leader can instead order an escort when at or adjacent to the wagon.

## Resolution and objective

Both brains receive the same complete, round-tagged snapshot. They stage
seven local command rewrites each; all fourteen messages enter the world at
one communication barrier. The world collects every actor's order before
starting physical resolution. Its PMR stages perform:

1. Movement, ammunition use, attack declaration and defensive posture.
   Target legality and attack power refer to the round-start state. Every
   actor's action consumes only its own body; all can execute in one wave.
   Moving away does not evade a hit declared from the starting snapshot.
2. Damage against the chosen targets, including their declared armor/brace.
   Mutual lethal attacks still land. Multiple hits on one target serialize
   locally but saturating subtraction commutes.
3. Regroup and leader rally. A destroyed squad cannot recover strength or
   morale through these effects.
4. Caravan movement. Escort moves the wagon one road edge only when the
   departure area contains no steady enemy, and the destination has at
   least one steady western squad and no steady eastern squad. Otherwise
   the wagon stays put. Bridge control is derived, not a stored flag.
5. Capture, delivery or deadline. East captures the wagon when at least one
   steady eastern squad occupies its area and no steady western squad does.
   West wins immediately on delivery to East Road; otherwise East wins
   after round 20. No requirement to eliminate all opponents.
6. Publish the next snapshot, or send the result to both leaders.

All combat, movement, morale, ammunition, control and victory rules use the
unchanged PMR + positive Datalog engine. The static Python assembler generates
roster facts, finite arithmetic and protection lookup tables, fixed-arity
control conjunctions and stage-completion barriers. The launcher selects
admissible transitions, displays the battlefield and reads named replay
orders; it does not calculate physical effects. The world validates legal
orders, but trusts the brain documents to submit one valid order per actor;
forged/invalid requests can stall a phase and are not a supported interface.

The three .pmr files are readable rule fragments, with static facts and
barrier rules assembled by scenario.py. Export complete self-contained text
programs if desired:

    python -m examples.bridge --export /tmp/bridge
    python -m petrell --world /tmp/bridge/world.pmr --brain /tmp/bridge/brain.pmr --players east west --brain-budget 7

The standard REPL also works, but its menus combine all as-yet-uncommanded
squads; the dedicated launcher groups them by actor. The named JSON replays
are not standard numbered REPL input. Each object lists a round's non-default
orders by actor; omitted orders mean wait. The launcher prints all fourteen
choices and the resulting battlefield. Both recordings are checked against
the actual engine with seeds 0 and 11.

## Runthrough A: The relief column (delivery)

West uses the north ford to send scouts around the bridge fight; east raids
the west bank in return. The wagon remains pinned there for six rounds.

| Round | Events | East fighters | West fighters | Wagon |
| ---: | --- | ---: | ---: | --- |
| 0 | Both full-strength bands deploy. | 30 | 30 | West Road |
| 1 | Both shields reach the bridge, eastern spears wade into both fords, archers exchange fire. West escorts to the bank. | 28 | 29 | West Bank |
| 2 | West's braced spears attack into the fords; the northern scout joins the attack. Eastern shield1 invades the west bank; eastern scout crosses the south ford. | 16 | 23 | West Bank |
| 3 | Western shields and archer destroy the raiding shield squad; western scout reaches east bank. Both leaders rally troops. Eastern scout contests the wagon. | 11 | 20 | West Bank |
| 4 | Western scout finishes eastern archer; both southern spear squads fall. East's remaining shield squad still contests the bridge. | 6 | 14 | West Bank |
| 5 | The western reserve shield wins the bridge, but the eastern scout still contests the caravan's departure. Escort fails; the western archer is routed. | 4 | 11 | West Bank |
| 6 | Western spear and scout route the raider even through its brace. Western archer withdraws to the road. | 2 | 11 | West Bank |
| 7 | Wagon crosses onto the secured bridge; scout races to east bank and archer reloads. | 2 | 11 | Bridge |
| 8 | Wagon reaches east bank. The eastern leader rallies the surviving scout. | 2 | 11 | East Bank |
| 9 | Eastern scout returns to contest the bridge; west scout occupies the exit and west leader moves to the bridge. | 2 | 11 | East Bank |
| 10 | Eastern scout dashes toward the exit, but a simultaneous shield strike from its starting area destroys it. Wagon reaches East Road. | 0 | 11 | East Road |

Result: west delivery victory. 140 physical orders, plus two final result
acknowledgements. West retains 11 fighters. Neither the final result nor the
casualties are scripted; the recording contains only selected actions.

## Runthrough B: The ford raid (capture)

East takes a different approach and attacks the wagon directly. The battle
ends without either band gaining exclusive control of the bridge.

| Round | Events | East fighters | West fighters | Wagon |
| ---: | --- | ---: | ---: | --- |
| 1 | Infantry converge on bridge and fords; archers trade volleys. | 28 | 28 | West Bank |
| 2 | Both ford fights inflict heavy casualties; east's north spear and south scout survive. | 20 | 18 | West Bank |
| 3 | Eastern scout reaches west bank; west scout and archer destroy eastern archer. Escort is blocked. | 15 | 14 | West Bank |
| 4 | North spear advances to west north; eastern scout cuts into the caravan guard while shield squads fight on the bridge. | 9 | 8 | West Bank |
| 5 | Northern spear thrust and scout attack finish the western archer at the wagon. The bridge fight remains contested. East captures the caravan. | 8 | 5 | West Bank |

Result: east capture victory. 70 physical orders, plus two acknowledgements.
Both sides retain fighters: local control of the caravan decides the battle.

## Validation

    python -m unittest discover -s tests -p test_bridge.py -v

Tests check both replays under two arbitration seeds, legal menus and state
trajectories against an independent Python model, two randomized games, an
all-wait 20-round deadline, roster and route constraints, and quit rollback.
The complete engine regression suite also passes. No changes to engine code.
