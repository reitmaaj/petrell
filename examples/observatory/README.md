# The ruined observatory

Two explorers reach an ancient observatory whose vault contains one relic.
Restore the observatory and be the first to claim it. Cooperate to repair the
machine, compete for the prize, or try to do everything yourself.

From the repository root:

    python -m petrell --world examples/observatory/world.pmr --brain examples/observatory/brain.pmr

Use the default players alice and bob. Choose numbered options at each name
prompt; 0 passes, q quits. Read the outgoing send atom to identify the action,
and the incoming view atom for its location, cargo, knowledge and last result.

## Map

                     archive (Alice starts)
                         |
    workshop -------- courtyard -------- generator (Bob starts)
                         |
                     observatory
                         |
                      [gate]
                         |
                        vault

## Mechanics

- The archive contains the access code. Reading it informs only the reader.
- The workshop contains one lens; the generator contains one battery.
- Each player carries at most one component. A component can be returned
  to its original location or installed in the observatory.
- The gate requires both installed components and an explorer who knows the
  code. Failed attempts return observations without changing these resources.
- Once the gate opens, either player can enter the vault.
- The relic can be claimed only once. If both players request it in one round,
  the existing world selection policy decides which valid request executes first.
- The winner receives an end message. A remaining explorer receives the same
  winner identity when they next submit an action. Select the resulting
  game_over transition to finish each brain. If the other explorer keeps
  passing, the REPL continues until that explorer acts or a player quits.

## Architecture

The entire game consists of world.pmr and brain.pmr; no game-specific Python
mechanics. The shared brain document is instantiated separately for each
player. Each brain knows the map and possible component sources, but not the
current world inventory or the other player's knowledge. Its single view
message is consumed by a decision, and the world sends a replacement view
after resolving it. A pass leaves that view in place, so information can
become stale. The world validates requests against its authoritative state.

The stock, cargo and socket facts conserve unique components. The derived running() guard holds while relic() exists, avoiding a shared
exclusive token. It disappears after a winning wave; independent actions in
that same wave may still complete. Adjacency, gate status, stock observations
and readiness to unlock are derived Horn relations, recomputed per wave. The
example assumes trusted brain rules, not adversarial network clients.
The hot-seat interface does not conceal earlier players' terminal output.

This game intentionally allows unproductive strategies: a player can hoard
a component or refuse to cooperate. There is no forced turn timer or AI.

## Recorded playthroughs

See [runthroughs](runthroughs/README.md) for two complete, reproducible games
with numbered input scripts, round-by-round commentary, and alternate winners.

Independent world actions can now execute in the same wave. All player requests
are staged until the round barrier, and all world responses are delivered at
quiescence. The recorded input scripts and their original seeds still work.
