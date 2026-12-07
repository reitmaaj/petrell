# Iliad (experimental vertical slice)

Run from the repository root:

    python3 -m examples.iliad --seed 7 --turns 150
    python3 -m unittest discover -s tests -p 'test_iliad*.py'

This branch is an initial experiment using Petrell's positive Horn views and PMR evaluator directly, not the complete Game brain network. All authoritative effects are PMR rewrites; the Python policy samples enabled actions using derived priorities. The event stream is symbolic; optional LLM rendering presents committed events. Human choices are restricted to voluntary transitions in the selected activity.

The reference arc is sacred insult, plague, compensation, honour grievance, withdrawal, divine petition, military crisis, delegation, loss, revenge, supplication and burial. No chapter counter drives the scenario. The priority and eligibility rules remain deliberately scenario-specific and require calibration. The current model does not establish that the full arc emerges, or that alternatives remain coherent.

Remaining work: independent private brains and beliefs; private-belief planning; geography and contingent logistics; general divine politics rather than bespoke interventions; all secondary episodes of Books 2–23; funeral protocols; validation of scene-based presentation and causal provenance; counterfactual testing. The cast includes agents who are not yet active in substantive mechanics. This is not a completed Iliad replica.

## Planning and geography

The policy now samples an actor, retains a purpose, and searches actual PMR successors with a bounded beam (depth 3, width 4). Predicted moves by other actors are optimistic assumptions, not commitments or private beliefs. Only the chosen live transition is executed. Plans are hints, not mandatory action sequences. The military front can progress from plain to wall to ships; crisis is derived from the ships front. The model still lacks independently simulated contingents and logistics.

Run the independent central-arc benchmark with:

    python3 -m examples.iliad.benchmark --seeds 20 --turns 150

No benchmark result or test execution is claimed for this revision. Full 24-book coverage remains outstanding.

## Declarative cognition

`cognition.pmr` defines goal formation, weighted progress, strategy selection and bonuses, affect arithmetic, and event authority. Affect is authoritative PMR state, updated atomically by the triggering rewrite (including in speculative successors). Python selects among derived candidates, performs bounded search and records presentation observations. Focus hysteresis, plan cache and generic scheduling counters remain procedural; this is still a shared-world model, not independent private brains. Goal progress uses ranked positive evidence and zero as the default; overlapping goals may coexist. No claim of identical seeded trajectories is made.

Roster and character initial state are in `roster.pmr`, the finite numeric relations in `tables.pmr`, and scheduling classifications in `activities.pmr`. Availability consumption and restoration are explicit in each transition; the old Python rule-rewriting compiler is no longer used. Python's scheduler is a generic grouping/aging algorithm parameterized by these facts.

Goal progress is factored into actor-only, target-only and pair-specific views, avoiding unnecessary cross-products. Numeric selection parameters are explicit PMR configuration facts. Python retains generic focus hysteresis and speculative plan hints; neither constitutes a separate authoritative character state.
