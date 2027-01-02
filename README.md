# Petrell

Petrell runs games described in Proteus-defined languages. The host loads
a definition, collects choices, presents observations, routes messages
and commits changes. The selected formalism supplies the rules of play.

## A complete game

[Nim](examples/proteus/nim/game.rules) uses the shared
[transition formalism](formalisms/transitions/).

```text
initial (white, black, 5)
(P, Q, N) -- P:K --> (Q, P, N-K) where K in [1, 2], K <= N
winner (P, Q, 0) = Q
view (P, Q, N) = [P, repeat(t, N), winner]
```

The left tuple matches the current position. Player `P` can choose any
listed `K` up to `N`. The right tuple swaps the players and subtracts
`K`. At zero, `Q` wins. The final line controls what players see.

[Hold](examples/proteus/hold/game.rules) uses the same formalism. Red can
move twice in a row or lose to Blue without Blue ever taking a turn.

## Simultaneous games

[Treasure Race](examples/proteus/treasure/game.rules) and
[bit exchange](examples/proteus/exchange/game.rules) share the
[protocol language](docs/protocols.md). Each participant keeps a local
state. Use `◇` for a decision, `←` for a complete inbox and `→` for the
successor. For example, a player can claim the treasure and then wait
for a private reply.

```text
(ready, treasure) ◇ take → (waiting, []) send world.take(cave)
(waiting, []) ← [world.won(cave)] → (waiting, won)
(waiting, won) ◇ ack_win → (owns, [])
```

A player who defers still sees the same offer even if another player
already took the treasure. Only a later reply reveals the loss.

## Play

Use Python 3.12 and a checkout of the private
[Proteus repository](https://github.com/reitmaaj/proteus). Access to
that repository is required. From the Petrell root, with the directory
`../proteus` available for a new checkout, run

```sh
git clone https://github.com/reitmaaj/proteus.git ../proteus
git -C ../proteus checkout --detach "$(cat proteus.rev)"
export PYTHONPATH="$PWD/../proteus"
python3 -m petrell
```

Allow a minute or more for the first load. On Linux, subsequent launches
reuse admitted grammars from `$XDG_CACHE_HOME/petrell` (default
`~/.cache/petrell`). Set `PETRELL_ARTIFACT_CACHE` to a private directory
to override the location or run `PETRELL_ARTIFACT_CACHE='' python3 -m petrell`
to disable disk caching for one launch. The games need only Python and
the Proteus checkout.

**Treasure race** uses one shared terminal. Alice and Bob each receive
an offer. Enter a menu number or its decision ID. Choose `take` to claim
the treasure, `decline` to give it up permanently or `0` to defer. A claim
requires acknowledgment on a later turn. Enter `q` to cancel the current
round and exit. The terminal history can reveal earlier inputs and views
to anyone at the keyboard.

Try a simultaneous claim with a repeatable draw, then play five-token Nim.

```sh
printf '1\n1\n1\n1\n' | python3 -m petrell --seed 17
python3 -m petrell.loader examples/proteus/nim/game.json --moves 2 2 1
```

White wins the scripted Nim game. Change `= Q` to `= P` on the winner
line and replay the same moves. Black now wins. To try the other game,
run `python3 -m petrell.loader examples/proteus/hold/game.json --moves hold finish`.

## Develop

```sh
make test
make bench
```

Set `PROTEUS_SOURCE` for Make if the checkout lives elsewhere. The test
runner rejects missing or skipped tests. The Linux benchmark separates
first load, cached load, move latency and peak process memory.

The [package and gameplay guide](docs/proteus.md) covers grammar extensions,
controller preparation, saves, private views and simultaneous choices.
Run only trusted packages and snapshots. See the [archive guide](docs/archive.md)
for older engines, commands, scenarios and saves.
