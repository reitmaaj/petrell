# Petrell

Petrell runs games written in Proteus. A modular grammar defines each
game's source language. A Proteus translator checks declarations and a
controller computes views, legal moves and outcomes. The Python host
loads packages, collects decisions and delivers messages.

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

White wins the scripted Nim game. Remove the line `take 2` from
[game.nim](examples/proteus/nim/game.nim) and rerun with
`--moves 1 1 1 1 1`. The available moves follow the scenario.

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
