# Natural-language presentation

Petrell's optional LLM presenter translates local states, deductions and legal
transition menus without interpreting a player's natural-language input or
executing model suggestions. The original engine and selection policy remain
authoritative. There is no model-driven game logic, tool use or conversation
history. The default CLI remains symbolic and requires no new dependencies.

## Setup

Install the optional transport dependency:

    python -m pip install -r requirements-llm.txt

For an OpenAI-compatible chat-completions endpoint, configure the base URL
(the API prefix, not the complete `/chat/completions` URL) and model:

    export PETRELL_LLM_BASE_URL=https://api.openai.com/v1
    export PETRELL_LLM_MODEL=YOUR_MODEL_NAME
    export PETRELL_LLM_API_KEY=YOUR_API_KEY
    python -m petrell --presentation llm

Alternatively, copy `conf.example.json` to `conf.json`, set `llm.model`,
`llm.base_url`, and optionally `llm.api_key`. Set `presentation.backend` to
`llm` or enable it on the command line. The default config location is
`conf.json` in the current directory; an explicit `--conf PATH` is supported.
The real config is gitignored. Prefer setting the key in the environment.
Never commit keys or place secrets in scenario context. There is no API-key
command-line argument.

Local OpenAI-compatible servers may use `http://127.0.0.1:PORT/v1` (or another
loopback address) with an empty API key. Remote endpoints require HTTPS.
Configuration precedence is CLI > environment > file > built-in defaults.
All `llm` and `presentation` fields in the example file have corresponding
`PETRELL_LLM_<UPPERCASE_FIELD>` and `PETRELL_PRESENTATION_<UPPERCASE_FIELD>`
environment variables; `PETRELL_PRESENTATION=llm` aliases the backend.
Boolean environment fields accept true/false/1/0. Unknown JSON settings,
invalid types, and missing model names in LLM mode fail before play.
Endpoint overrides never silently carry a lower-precedence key to a different
base URL. Supply a new environment key (or explicitly empty key) along with
the endpoint override. Redirects and ambient HTTP proxy configuration are
disabled. HTTPX verifies TLS normally. The `token_parameter` setting supports
`max_tokens` (default, for broad OpenAI-compatible interoperability) and
`max_completion_tokens`. Set `json_mode` false for endpoints which do not
support `response_format: {"type":"json_object"}`. The response is locally
validated in either case. Other provider-native protocols need an adapter.

## Play and replay

    python -m petrell --presentation llm
    python -m petrell --world examples/observatory/world.pmr --brain examples/observatory/brain.pmr --presentation llm
    python -m examples.melee --presentation llm --replay
    python -m examples.bridge --presentation llm --replay capture

All existing numerical and named replay choices remain valid. `s` shows the
exact symbolic frame and menu without another API request or a game action.
`--show-symbolic` automatically displays exact data alongside narration.
`--presentation symbolic` overrides configured LLM mode and uses the old
interface. `--format` and bridge `--export` do not invoke the model.

Choose granularity with `--presentation-mode`:

- `decision` (default): initial and committed-round state summaries, plus
  each intermediate private selector state and every displayed option.
- `round`: committed state summaries and translation of all menus, without
  repeating the full staged state for each menu. Useful for the bridge game.
- `trace`: decision mode plus each committed local rewrite wave, with its
  exact applied batch and before/after differences. World-wave narration
  requires `--spectator` (also available for world round summaries).

Player frames use only that brain's local state, its own Datalog closure,
local previous state and exact admissible choices. A selector sees the
actual staged local snapshot, not an outdated committed state. The trace
observer records immutable wave events inside the transaction and publishes
them only on commit; abort discards them. Trace mode collects events until
the next committed summary and detaches at session exit. Incoming mail
appears in committed state summaries after the communication barrier.
A decision frame is marked as staged by its kind, not reported as a completed
world action. The trace shows intermediate world changes only after the world
transaction commits. No new scheduling rules are introduced.

**Privacy:** LLM mode sends game information to the configured endpoint.
Player requests never contain another component's private state or the
omniscient world by default; `--spectator` explicitly sends world information
in separate frames. Scenario context is shared descriptive material and must
not contain undiscovered secrets. The model service and local hot-seat host
are trusted for confidentiality; separate requests do not create an
authentication boundary. Spectator output must not be used on a private
player display. The scenario context, natural-language narrative and option
labels are never used as instructions to the engine.

## Architecture

`petrell/presentation/`:

- `frame.py`: frozen frame, counted facts, derived set/deltas, applied batches,
  option IDs and exact symbolic fallback. Arbitrarily large resource counts
  use decimal strings instead of expanding a multiset.
- `config.py`: typed immutable configuration, strict JSON, environment/CLI
  overrides and endpoint-bound credential handling.
- `http.py`: optional synchronous HTTPX chat-completions adapter with one
  pooled client, timeout, response size limits and no model tools.
- `presenter.py`: bounded request splitting, strict ID/schema validation,
  ordered reconstruction, in-memory LRU and full-frame fallback.
- `session.py`: local perspective and delta bookkeeping, commit/decision/trace
  lifecycle, and integration into the game interfaces.

A frame contains the component, barrier epoch, kind, current counted state,
current derived facts, additions/removals relative to a previous snapshot,
actual applied transitions (trace only), and numbered exact options.
Each option separates consumes, read-only guards and produces. The scenario
context defaults to `presentation.txt` next to the scenario's world file,
with `--context PATH` available. All supplied scenario context is treated as
data; the fixed system prompt instructs the model to translate faithfully.
The model must return one JSON object with `narrative` and `options`, each
option containing exactly integer `id` and string `text`. Reject missing,
duplicate, unknown or Boolean IDs, extra keys, invalid/empty labels, malformed
JSON, tool calls, refusals and truncated outputs. Responses may reorder IDs;
the application restores original menu order. All actual selections use the
original Transition objects. Output is terminal-sanitized; narration lines
are visibly distinct from the authoritative numbered menu.

The frame may be split into deterministic chunks under the exact serialized
request-byte limit, the maximum options per request and maximum chunk count.
No row or option is silently omitted. Oversized indivisible records or too
many chunks fall back for the entire frame. Each valid chunk is cached by a
hash of its complete request (prompt, endpoint, model, component, context,
state, deltas and options), excluding credentials. The cache is bounded by
entry count and in memory only. There is deliberately no reuse of a label in
a different context unless the complete request is identical. HTTP errors
429/5xx, transport failures and invalid model output can retry up to the
configured count per chunk; other HTTP errors and size-limit failures fall
back immediately. Retries are bounded and immediate. A failed chunk cannot
expose a partial translated menu. API error bodies are never printed. The
HTTPX timeout bounds I/O operations; an elapsed-time check also applies while
reading the response. It is not a hard process-wide deadline.

## Tests

    python -m unittest discover -s tests -p 'test_presentation_*.py' -v
    python -m unittest discover -s tests -v

The new pyramid includes configuration and validation unit tests, immutable
frame/large-integer/delta tests, property-style chunk partitioning, cache and
fallback tests, actual network phase/rollback integration tests, HTTP protocol
and adversarial response tests using a real loopback mock server, and CLI
subprocess E2E tests. The E2E suite runs a private two-player game with file
and environment configuration, the observatory replay, the melee replay, and
the bridge capture replay. The mock returns labels in reverse order and can
return invalid IDs, malformed JSON, refusals, HTTP errors or delayed responses.
It records requests to check privacy, credential handling and actual byte
bounds. HTTP tests skip when the optional dependency is absent; the remaining
unit/integration tests require no third-party packages. Test with a clean
configuration/environment to preserve the old symbolic regression fixtures.

Validation for this change: 65 new test methods and 16 original CLI/REPL
regression methods passed in CPython 3.13 with HTTPX 0.28.1. The source and
scenario fixtures for the local checkout were verified against the repository
blob hashes. The entire previous 173-test suite was not rerun because a full
Git checkout was not available in the execution environment. No live model or
paid endpoint was called. Mock responses establish the transport and game
invariants, not the semantic quality of any actual model's translations.

## Limits and next iterations

Natural-language factual accuracy is not formally verified by a JSON schema.
The exact representation is always available; use it whenever a description
seems ambiguous. Large histories can lead to many chunks, repeated static
facts, substantial token cost, or symbolic fallback. `round` mode reduces
requests for deliberation-state narration but still translates every menu.
Calls are synchronous and can be slow; there is no cross-frame semantic label
cache, circuit breaker, persistent cache, streaming narration or asynchronous
prefetch in this initial version. Trace capture stores selected local snapshots
until their barrier commits; direct API users enabling it must drain events.
No changes to the PMR/Datalog language or game mechanics are needed to add
other presenters or provider adapters.
