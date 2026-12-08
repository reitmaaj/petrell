# Declarative Petrell (experimental)

Petrell includes an independent PMR-free runtime. The PMR+Datalog and
categorical engines remain first-class alternatives; this entry point does not
import the PMR engine. No game-specific Python is needed.

Install the existing optional HTTP dependency:

    python3 -m pip install -r requirements-llm.txt

Set PETRELL_LLM_MODEL, PETRELL_LLM_API_KEY and (if needed)
PETRELL_LLM_BASE_URL, or configure conf.json as before. Use the existing
OpenAI-compatible chat-completions configuration. For long resolutions,
increase PETRELL_LLM_MAX_OUTPUT_TOKENS and PETRELL_LLM_MAX_REQUEST_BYTES as
appropriate. The entire current world and recent history go to the configured
provider; use a trusted provider or local endpoint.

    python3 -m petrell.declarative examples/iliad_llm --human hector --save iliad.db --verify
    python3 -m petrell.declarative examples/iliad_llm --save iliad.db --replay
    python3 -m unittest discover -s tests -p test_declarative.py

Omit --human for autonomous play. --turns limits committed transitions rather
than fictional time. Reuse the same save file to continue. Replay needs no LLM
and checks that the journal reconstructs the saved state. Do not expose the
save database to a player who should not see private information.

## Author a game

Create a directory containing state.json and rules.md. The initial envelope
has time (nonnegative integer), records (arbitrary JSON objects keyed by
stable IDs), focus (scope, detail, horizon), checkpoints (ID to at/context),
and finished (boolean). All field meanings inside records belong to the author.
Choose a time unit in the rules. There are no built-in characters, locations,
combat systems, or narrative mechanics.

The model first proposes a scope, horizon, actor and intentional options;
the human or autonomous recommendation chooses one. A second call resolves
the attempt, returning a record/checkpoint patch, end time, event, public
narration and next focus. Optional --verify invokes an independent semantic
review prompt. Failed structural validation or negative review retries the
same choice up to three times, then fails without committing. SQLite commits
the snapshot and accepted event/inference trace together under revision
checking. Historical events are immutable through the engine API.

Scope and semantic detail are free-form, not predetermined zoom levels.
A horizon limits how far one transaction can advance; the earliest pending
checkpoint bounds it further. At a due checkpoint the model may commit
zero-time events while consuming or rescheduling the checkpoint. Background
activity is modeled by ordinary records and checkpoint contexts. There is
one global committed clock, no independently advancing regional clocks.
Record replacement is explicit and atomic, not an unrestricted code execution.

## Limits

Semantic admissibility, hidden-information discipline, causal completeness,
aggregate accounting and zoom consistency depend on the model. Verification
does not prove them. Python checks only protocol structure, monotonic time,
horizon/checkpoint limits, state revision and atomic persistence. The model
can still stall through repeated zero-time changes; use a turn budget.
No equality of coarse and fine simulation distributions is claimed.
This prototype sends the complete state and the last 32 event summaries;
there is no retrieval of older history or state projection yet. Requests
exceeding configured byte limits fail rather than truncate state silently.
The journal retains accepted inference inputs and outputs, which grow with play.
No in-flight player choice is persisted until the transition commits.
No live-provider narrative-quality evaluation is implied by unit tests.
