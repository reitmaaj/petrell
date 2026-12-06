# Observatory runthroughs

Two complete games, recorded as numbered REPL inputs and checked by replay tests.
Run from the repository root with the default players Alice and Bob. The seed
controls the world transition selector, not player choices.

## A. Cooperation followed by a race

    python -m petrell --world examples/observatory/world.pmr --brain examples/observatory/brain.pmr --seed 0 < examples/observatory/runthroughs/cooperative.txt

Both players contribute to the repair. They enter the vault in the same round
and compete for the single relic. Numbers in parentheses correspond to the
actual menu choices. A pass (0) preserves the player's previous observation.

| Round | Alice | Bob | Result |
| --- | --- | --- | --- |
| 1 | Read archive (2) | Take battery (2) | Alice learns the code; Bob acquires the battery. |
| 2 | Courtyard (1) | Courtyard (1) | Both reach the hub. |
| 3 | Workshop (4) | Observatory (3) | They split up. |
| 4 | Take lens (2) | Install battery (3) | Battery installed. |
| 5 | Courtyard (1) | Pass (0) | Alice carries the lens. |
| 6 | Observatory (3) | Pass (0) | Both at observatory. |
| 7 | Install lens (3) | Pass (0) | Both sockets filled. |
| 8 | Unlock (3) | Pass (0) | Gate opens. |
| 9 | Vault (2) | Vault (2) | Both enter. |
| 10 | Claim relic (2) | Claim relic (2) | Alice wins. |
| 11 | Acknowledge (1) | Acknowledge (1) | Both brains terminate. |

Final REPL excerpt (interactive inputs shown):

    alice:
    1. recv("world", "end", "alice") -> game_over("alice").
    0. pass (q to quit)
    alice> 1

    bob:
    1. recv("world", "end", "alice") -> game_over("alice").
    0. pass (q to quit)
    bob> 1
    No available actions.

The exact same numbered inputs with --seed 1 produce a Bob victory.
The physical resource and world selection policy, rather than a hardcoded
winner or a different player choice, determine the outcome of the race.

## B. Competition, failed attempts and recovery

    python -m petrell --world examples/observatory/world.pmr --brain examples/observatory/brain.pmr --seed 4 < examples/observatory/runthroughs/competitive.txt

Alice initially competes for the battery instead of visiting the archive.
She wins that contest, then returns the component. Bob eventually obtains it
and wins the relic even though he never learns the access code.

| Round | Alice | Bob | Result |
| --- | --- | --- | --- |
| 1 | Courtyard (1) | Pass (0) | Alice heads toward generator. |
| 2 | Generator (2) | Pass (0) | Both at generator. |
| 3 | Take battery (2) | Take battery (2) | Alice obtains battery; Bob gets already_taken. |
| 4 | Return battery (2) | Pass (0) | Battery available again. |
| 5 | Courtyard (1) | Take battery (2) | Bob's second attempt succeeds. |
| 6 | Archive (1) | Courtyard (1) | They split up. |
| 7 | Read archive (2) | Observatory (3) | Alice learns code. |
| 8 | Courtyard (1) | Install battery (3) | Battery installed. |
| 9 | Workshop (4) | Vault (2) | Bob gets gate_locked. |
| 10 | Take lens (2) | Pass (0) | Alice acquires lens. |
| 11 | Courtyard (1) | Pass (0) | Alice carries lens. |
| 12 | Observatory (3) | Pass (0) | Both at observatory. |
| 13 | Unlock (4) | Pass (0) | Alice gets missing_lens: carrying is not installing. |
| 14 | Install lens (3) | Pass (0) | Both sockets filled. |
| 15 | Unlock (3) | Pass (0) | Gate opens. |
| 16 | Pass (0) | Vault (2) | Bob enters while Alice waits. |
| 17 | Pass (0) | Claim relic (2) | Bob wins. |
| 18 | Vault (2) | Acknowledge (1) | Alice learns the outcome instead of entering. |
| 19 | Acknowledge (1) | No options | Both brains terminate. |

For example, after round 3 Bob's next menu contains the failure observation:

    recv("world", "view", "generator", "empty", "unknown", "already_taken")

His brain can still offer another take attempt, because its rules describe
possible intentions rather than guaranteed world transitions. After Alice
returns the battery, the same intention succeeds.

After round 13 Alice receives:

    recv("world", "view", "observatory", "lens", "orion", "missing_lens")

The world distinguishes a carried component from an installed one. This is
why the code alone does not open the gate.

## What these demonstrate

- Independent local menus and stale private observations.
- Competition for one resource without duplicating it.
- World-side validation, failure messages and recovery.
- Cooperative actions changing shared affordances.
- A single authoritative winner and termination of both brains.

The input files contain only ordinary REPL commands; neither the engine nor
the scenario rules are modified by a replay. The scripts rely on the current
menu ordering and seeded world selection; menu changes may require updating
the recorded numbers.

Run the replay tests:

    python -m unittest discover -s tests -p test_runthroughs.py -v

They check that every recorded choice is accepted, the scripts are fully
consumed, the expected winner is unique, the relic disappears, and both
brains and the world reach quiescence. The competitive test also checks the
failure and return observations.
