# Protocol games

A protocol game describes simultaneous choices, private views and directed
messages. [Treasure Race](../examples/proteus/treasure/game.rules) and
[bit exchange](../examples/proteus/exchange/game.rules) use the same
[grammar](../formalisms/protocols/Protocols.mg),
[T translator](../formalisms/protocols/translate.proteus) and
[T controller](../formalisms/protocols/controller.proteus). Each game needs
one UTF-8 rules file and a manifest.

```json
{"formalism": "protocols", "scenario": "game.rules"}
```

## Two peers, one secret each

```text
player a, b as peer
channel a → b : bit
channel b → a : bit

role peer
  initial ([], [])
  view ([], R) = [open]
  view (zero, R) = [zero, R]
  view (one, R) = [one, R]
  ([], R) ◇ B → (B, R) send P.bit(B) where B ∈ [zero, one], R ∈ [[], zero, one], P ∈ peer, P ≠ self
  (M, []) ← [P.bit(B)] → (M, B) where B ∈ [zero, one], M ∈ [[], zero, one], P ∈ peer, P ≠ self
```

Each local pair stores my bit and the received bit. If A chooses first and B
defers, B can already hold A's bit. B still sees `[open]` and the ordered
menu `zero, one`. Only after B chooses does the view disclose A's bit.

With the [pinned checkout](../README.md#play) on `PYTHONPATH`, run this
example from the Petrell root.

```python
from petrell.loader import load_network
from petrell.mechanics_network import DEFER, play_round

net = load_network("examples/proteus/exchange/game.json")
s = net.initialize()
s = play_round(net, s, lambda n, *_: "one" if n == "a" else DEFER, max_steps=0)
assert net.observe(s, "b", "b") == ["open"]
assert net.decisions(s, "b", "b") == ("zero", "one")
s = play_round(net, s, lambda *_: "zero", max_steps=0)
assert net.observe(s, "a", "a") == ["one", "zero"]
assert net.observe(s, "b", "b") == ["zero", "one"]
assert not net.eligible(s)
```

## Writing rules

Keep the spacing shown above, two spaces inside each role, and a final
newline. The grammar accepts LF and CRLF. Use lowercase names and uppercase
variables, with ASCII letters, digits and underscores after the first letter
(lowercase letters only in names). The operator glyphs form part of the syntax.

| Declaration | Meaning |
| --- | --- |
| `player a, b as peer` | Give each participant an independent copy of the same role. Each acts under its own name. |
| `auto world as vault` | Run this component before active players whenever it offers actions. |
| `channel a, b → world : take` | Permit both senders to send the named topic to world. Lists expand by Cartesian product. |
| `initial (ready, [])` | Start in a fixed-width local tuple of atoms or nil. |
| `view (S, M) = [S, M]` | Project a single value or a flat list for this component's viewer only. |
| `(ready, treasure) ◇ take → (waiting, []) send world.take(cave)` | Offer a decision and declare the successor and ordered emissions. |
| `(waiting, []) ← [world.won(cave)] → (waiting, won)` | Accept exactly this inbox in the staged local state. |

Declare each role once and supply exactly one body. Use `self` to refer to
the current instance. Each action or reception variable needs one finite
generator in its trailing `where` list. Use `P ∈ peer` for instances in
declaration order, `B ∈ [zero, one]` for distinct literals and `P ≠ self`
to filter existing bindings. The leftmost generator varies slowest. Menu
order follows rule order, then generator order. The host reserves deferral.
Do not declare `defer` or nil as a decision ID.

The translator checks the initial state and both ends of all expanded
local rows. A state can lack decisions while awaiting delivery. Each state
must match one view. Variables in a view bind directly from the local pattern,
and repeated variables require equal fields. Foreign viewers get an empty
view and no decisions. For each player, equal views must yield identical
ordered menus, including inactivity. Automatic components may expose a
narrower view to the host while using a different menu for resolution.

The translator rejects duplicate actions and overlapping whole-inbox
rules. No first-match priority applies. The router supplies the actual
sender. Interleaving between senders does not matter. Within each sender
the order and multiplicity must match. A message carries one atom or nil.
Reception cannot emit. A reply requires another action at a later step.
An empty inbox leaves the staged state alone.

## Running rounds

Call `settle(net, net.initialize(), resolve, max_steps=limit)` for initial
automatic work. Then call `play_round(net, state, choose, resolve, max_steps=limit)`
from a settled position. Both functions live in `petrell.mechanics_network`.
They return a state. Publish it only on success.

- Each choice sees one local observation and menu from the same frozen
  position. Return `DEFER` to skip that player's action. A deferred or
  passive port can still receive messages. All-defer advances the epoch.
  Returning `None`, EOF or interruption cancels collection and preserves
  the original state object.
- Apply all selected actions before delivering each complete inbox once.
  A failed selection, route, reception or budget aborts the step.
- Automatic components act together at a separate barrier. A singleton
  menu needs no input. For larger menus supply `resolve(component, menu)`.
  Pass a list via `records` to retain each non-forced selection
  as a triple of component, ordered menu and ID after successful settlement.
  Replay the same player choices and return those IDs in order, checking
  the recorded component and menu before each return.
- `max_steps` counts automatic batches. Exhaustion raises `Inconclusive`.
  Play ends when no port can act. Local checks cannot prove eventual
  termination or rule out unintended deadlocks. Large finite tables can
  exhaust preparation limits.

Keep callbacks pure or manage their external effects separately, including
random draws. Use trusted definitions, callbacks and private snapshots. A
shared terminal can reveal earlier inputs. Observations control the gameplay
interface, with no process isolation from the host or combined save.

## Integration and compatibility

The trusted descriptor opts into `"output": "network-v1"`. Use
`load_network` for this output and `load` for a single controller. After
one checked read and replay, T returns a versioned network envelope.

```text
["ok", ["network-v1", [[name, configuration], …],
        [[sender, receiver, topic], …], [automatic_name, …]]]
```

The loader validates the wiring before specializing the same controller for
each instance. Only the formalism interprets configurations. A rejected
translation can carry a string or `[reason, role, ordinal, key]`. The length
of the ordinal list counts clauses from one within a role, including views.
An empty ordinal indicates a role-wide error. No Python rule expansion,
global state product or execution-time parser participates in play.

The controller implements [position summaries](proteus.md#position-summaries),
`emit` and `receive`. The host validates received states and recomputes
summaries on restore. Changing the source or controller changes snapshot
identity. For former three-package race saves use
[the last compatible revision](https://github.com/reitmaaj/petrell/tree/d5e74110fa7f82dfe659dc7f6aa420c5d71e60c6).
The test reference keeps those original packages in `tests/fixtures/legacy-treasure/`.

## Reproduce the comparison

```sh
git worktree add --detach ../petrell-before-protocols d5e74110fa7f82dfe659dc7f6aa420c5d71e60c6
PYTHONPATH=../proteus python3 -S -m tools.bench_protocols \
  --baseline ../petrell-before-protocols --loads 3 --games 60 > protocols.json
```

Use the same pinned Proteus checkout for both trees. The output separates
cold admission, warm fresh-process loading, same-process reload, and complete
prepared games. Each script checks both players' final views. Timings
exclude those assertions. A separate pass counts calls and native steps.
