# Experimental Proteus and Rosetta mechanics engines

These are independent optional engines. Existing PMR, categorical and LLM
entry points remain unchanged. No external dependency is imported until an
experimental engine is constructed.

## Run

Use sibling checkouts (Python 3.10+ for upstream implementations).

    git -C ../proteus checkout ee8e8ff66cb06285fe0a66dbe44c7627ce449744
    git -C ../rosetta checkout ac4dc614f635428965206298aea9bb5bad8dd375
    PYTHONPATH=../proteus python -m petrell.proteus examples/proteus/nim/game.proteus --moves 2 2 1
    PYTHONPATH=../rosetta python -m petrell.rosetta examples/rosetta/detective/game.json --moves search_registry read_case interview_witness
    PYTHONPATH=../proteus:../rosetta python -m unittest discover -s tests -p test_experimental_mechanics.py -v

Omit --moves for interactive play. Set PYTHONPATH to other explicit checkouts
for research. Tests skip absent optional dependencies; CI explicitly imports
both first so missing checkouts cannot produce a false passing integration gate.
The compatibility workflow checks pinned revisions on the integration branch
and upstream main on its schedule after merging.

## Protocol v1

The host only transports decisions, displays actor-local views, enforces that
an offered decision belongs to the active actor, and publishes successful
advances. Engine state and specification remain opaque. Engine methods must
not mutate pre-state or perform irreversible effects. There is no common rule
language. Snapshots are trusted persistence records, not validated save uploads.
They identify the adapter, specification and imported dependency fingerprint.
The fingerprint includes checkout HEAD and tracked worktree diff where git
metadata is available, plus the directly imported source files. It does not
establish complete reproducibility of arbitrary installed dependencies or
untracked transitive modules. Use pinned clean checkouts for reproducible play. No arbitrary code sandbox is provided.

### Proteus

A native depth-zero T artifact named game receives a proper list containing
an operation name and arguments. Values are strings or proper lists; nil
encodes an empty list. This initial transport restricts the observation port,
not Proteus itself.

| Request | Native reply |
| --- | --- |
| [init] | initial native state |
| [turn, state] | actor string or nil |
| [observe, state, actor] | observation |
| [decisions, state, actor] | distinct decision ID strings |
| [advance, state, actor, decision] | [ok, next-state] or [reject] |

The program owns turn changes, outcome and legal moves, including Nim's
token consumption. The adapter does not implement these rules. Native limits
raise Inconclusive rather than an illegal-move result. Other native roots,
resumable capability calls, migration evidence and general interactive trace
preservation are subsequent increments; this is not a migration proof.

### Rosetta

A JSON game manifest references a native .ros theory, an actor, initial
information grouping, goal grouping and acquisition rules (id, requires,
grants). Group names resolve using the upstream parser. The native closure
decides whether prerequisites and goals follow; the generic acquisition
operation unions newly supplied atoms into the acquired set. No-op actions
are omitted. The model describes availability of information, not its values,
physical objects or truth of unknown propositions. Failure to establish a
goal does not assert its semantic impossibility. Arbitrary state updates,
multi-observer communication, residual search, execution of correspondences
and dynamic theory admission remain future work.

## Development boundary

Keep upstream-specific imports in adapter modules. Do not fork either project,
force a shared representation, or change its axioms to suit Petrell. Pin
working revisions, test newer revisions separately, and update pins only after
passing the conformance suite. Existing engine APIs are not yet adapted to
this new experimental boundary. No native solver or Lean dependency is
required for these initial examples.
