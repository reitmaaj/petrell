# Banner of the Hill

Eight rival adventurers race up a hill to seize a ruined watchtower and raise
its flag. This is a D&D-inspired free-for-all, not a simulation of the official
D&D rules. All combat, geography, class powers, timing and victory conditions
live in two ordinary PMR + positive Datalog documents.

## Play

From the repository root:

    python -m examples.melee

Choose a numbered transition at each class-name prompt. In the ground rule's
left side, `turn` carries the round, identity, class, location, HP and remaining
ability charges. The outgoing `act` message identifies the action and target.
Choose `wait` (option 1) to spend a physical turn doing nothing. The generic
REPL's `0` defers submission instead: the world waits for all eight requests,
so a deferred player will be prompted again. `q` quits. Downed characters have
only the wait option. After a victory or draw, choose the final acknowledgement
for each brain. Hot-seat play is local; no network clients are required.

## Battlefield

    north ----- rampart ----- tower
                   |            |
    west ----- courtyard --- gatehouse ----- south
                   |
                  east

All eight solid paths are bidirectional; the exact edge list is in world.pmr.
The rogue additionally knows a secret west-tower route in both directions.

| Class / player | Start | Max HP | Special ability (two uses each) |
| --- | --- | ---: | --- |
| Barbarian | North | 6 | Rage: deal 3 HP damage to a co-located rival. |
| Cleric | South | 5 | Heal: restore 3 HP to a co-located living character, including self. |
| Fighter | West | 6 | Second wind: restore 2 HP to self. |
| Monk | East | 5 | Dash: move two path edges in one action. |
| Paladin | South | 6 | Smite: deal 2 HP damage to a co-located rival and restore 1 HP to self. |
| Ranger | North | 5 | Shoot: deal 2 HP damage at distance zero or one. |
| Rogue | West | 4 | Sneak: use the secret route between west and tower. |
| Wizard | East | 4 | Firebolt: deal 3 HP damage at distance up to two. |

Everyone can move one edge, strike a co-located opponent for 1 HP, wait, or
attempt to raise the flag from the tower. At 0 HP a character is permanently
downed. Health never exceeds its class maximum. Specials consume one charge;
charges do not regenerate. There are no dice rolls, teams or respawns.

## Simultaneous resolution

Every brain receives a complete public battlefield snapshot tagged with the
round number and one private turn token. Old snapshots remain as a bounded
history and cannot enable actions for later rounds. All players independently
commit one intention; the network publishes those intentions at its barrier.
The world waits until all eight have submitted. Its own PMR phase rules then:

1. Compile all actions from the same pre-action state: move bodies, spend
   charges, and create one impact and one flag-intention record per character.
   Each action consumes only its own character body, and reads other bodies
   through derived guards. Attacks use positions at the start of the round;
   movement does not evade a hit already declared from that snapshot.
2. Apply all damage. Hits from a character downed in that round still land.
   Multiple impacts on one target serialize as local rewrites but saturating
   subtraction gives the same resulting HP regardless of their ordering.
3. Apply healing to survivors, capped at maximum HP; healing cannot revive.
4. Check flag intentions after movement, damage and healing. A claimant must
   still be alive on the tower with no living rival there. Downed bodies do
   not contest it. Rival characters elsewhere need not be defeated.
5. Publish the next observations, or the unique winner. If round 16 finishes
   without a successful claim, the match ends in a draw.

The body, impact, mend and flag tokens are linear PMR resources. Adjacency,
range, health arithmetic tables, class conditions and tower control are Horn
relations. Finite lookup facts replace arithmetic builtins. The stage barriers
consume exactly one completion token for each of the eight named players.
No mechanics are implemented in the Python launcher. It only loads the two
PMR documents and runs the standard Game/REPL. The scenario assumes trusted
brain documents and valid menu choices; it is not a network security protocol.
The bounded 16-round game avoids an unbounded observation history.

Regenerate both PMR files from the editable roster, map and rule templates:

    python -m examples.melee.build

## Recorded runthrough

    python -m examples.melee --replay

Or use the standard CLI with the saved numbered choices:

    python -m petrell --world examples/melee/world.pmr --brain examples/melee/brain.pmr --players barbarian cleric fighter monk paladin ranger rogue wizard --seed 0 < examples/melee/runthrough.txt

The replay runs for 12 physical rounds and eight final acknowledgements
(104 numbered inputs). All eight class abilities appear. It ends with the
fighter raising the flag with 1 HP. The same recorded inputs give identical
snapshots and winner with arbitration seeds 0 and 11. The script depends on
current menu ordering; it is not a hardcoded winner.

| Round | Events |
| ---: | --- |
| 1 | Rogue sneaks directly onto the tower; monk dashes to gatehouse. Ranger shoots barbarian, wizard hits fighter from two edges away. |
| 2 | Barbarian, cleric and monk reach the tower. Paladin smites monk on his way there. Rogue attempts to raise the flag but the tower is contested. Fighter uses second wind. |
| 3 | Barbarian rages at rogue and monk strikes rogue, downing him. Rogue's simultaneous strike still lands. Ranger shoots barbarian; wizard hits cleric; cleric heals monk. Paladin enters the tower. |
| 4 | Barbarian rages at paladin but monk downs barbarian. Cleric cannot revive him. Paladin smites monk and heals himself. Fighter and ranger enter the tower. |
| 5 | Cleric falls to two simultaneous strikes. Wizard enters the tower. |
| 6 | Ranger and wizard down paladin. Monk, fighter and wizard exchange blows. |
| 7 | Fighter downs monk, whose final strike still lands. Wizard and ranger trade blows. |
| 8 | Fighter uses his last second wind while ranger strikes him. Wizard hits ranger. |
| 9 | Fighter wounds wizard; wizard wounds ranger; ranger wounds fighter. |
| 10 | Fighter downs wizard, whose final strike leaves ranger at 1 HP. Fighter has 2 HP. |
| 11 | Fighter and ranger strike simultaneously. Ranger falls and fighter survives with 1 HP. |
| 12 | Fighter raises the uncontested flag. All eight brains receive the result. |

HP at the end of each round (zero means downed):

| Round | Barbarian | Cleric | Fighter | Monk | Paladin | Ranger | Rogue | Wizard |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Start | 6 | 5 | 6 | 5 | 6 | 5 | 4 | 4 |
| 1 | 4 | 5 | 3 | 5 | 6 | 5 | 4 | 4 |
| 2 | 4 | 5 | 5 | 3 | 6 | 5 | 4 | 4 |
| 3 | 1 | 2 | 5 | 5 | 6 | 5 | 0 | 4 |
| 4 | 0 | 2 | 5 | 3 | 4 | 5 | 0 | 4 |
| 5 | 0 | 0 | 5 | 2 | 2 | 5 | 0 | 4 |
| 6 | 0 | 0 | 4 | 1 | 0 | 5 | 0 | 3 |
| 7 | 0 | 0 | 3 | 0 | 0 | 4 | 0 | 2 |
| 8 | 0 | 0 | 4 | 0 | 0 | 3 | 0 | 2 |
| 9 | 0 | 0 | 3 | 0 | 0 | 2 | 0 | 1 |
| 10 | 0 | 0 | 2 | 0 | 0 | 1 | 0 | 0 |
| 11 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| 12 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |

Tests replay all numbered inputs through the actual REPL under both seeds,
check the snapshots, ability use, HP and terminal states, verify the generated
PMR documents and exercise the 16-round all-wait draw.

    python -m unittest discover -s tests -p test_melee.py -v
