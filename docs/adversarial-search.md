# Adversarial search migration

An optional search declaration supplies max_length, wins (one Boolean
expression per Agent) and evaluation (weighted Boolean expressions from
player zero's perspective). Terminal draws score zero; both winners is
invalid. Nonterminal evaluation is normalized by 1 + sum of absolute
weights, so all heuristic values lie strictly between -1 and 1.

Only two-player, fully public, sequential games with one outcome per
decision are accepted. Each reached action must have exactly one enabled
outcome; no randomness or hidden state enters this provider. The declared
length is checked on visited states. Stable action IDs are mixed-radix
ordinals of the grounded rule parameters, offset by rule. Speculative
execution uses the same effects, refresh and invariant checks as normal
execution without recording a path or issuing an authoritative command.
Only the root action selected from the current menu is subsequently
committed by the ordinary game loop.

This increment deliberately retains Python callbacks for the existing
interpreter. Search itself runs in libcat89. Native program compilation,
history-aware draw semantics, reversible updates, and chess remain
subsequent work. Interregnum keeps its default policy and unchanged rules.

## Native grounded game execution

For supported specifications the default adversarial model now compiles
ground actions and acyclic predicates into libcat89's game_program
extension. Guards, effect values, simultaneous writes, postconditions,
terminal values and heuristic evaluation all execute in C during search.
The existing interpreter remains the authority for committed play and an
independent reference: each selected root action's successor and root
menu must agree. --search-model callback explicitly selects the migration
oracle. No silent fallback occurs for unsupported compilation.

The subset currently excludes recursive predicates, refresh/path fields,
dynamic write targets and conditional/multiple outcomes. It uses a
bounded grounded action space and validates nominal expression types.
A rule may declare an "ensures" expression evaluated in the successor
with the same parameter bindings. A false postcondition filters a move.
The reference interpreter checks it both during admission and commitment.

Native compilation shares identical grounded expressions, folds immutable
lookups and Boolean constants, and accepts immutable table lookup indices
as fixed write targets. Immutable data tables are shared across native
successors. The optional search.terminal_no_actions treats exhaustion of
legal moves as terminal; explicit winner predicates determine the outcome.

The chess authoring example emits a declarative board, static geometry,
guards, simultaneous effects and self-check postconditions. The C
program's perft traversal counts legal action sequences independently of
evaluation and search. See examples/categorical/chess/README.md for scope
and known rules omissions.
