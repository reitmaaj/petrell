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
