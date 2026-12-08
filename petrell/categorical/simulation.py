"""Headless serial simulation through the same authoritative Game API."""
from collections import Counter
from hashlib import sha256
import json
from random import Random
from time import perf_counter, process_time


def digest(state):
    return sha256(json.dumps(state.values, separators=(",", ":")).encode("ascii")).hexdigest()


def simulate(game, *, rounds, seed=0, on_step=None):
    """Execute scheduled decisions without observation or presentation work.

    The optional trusted test callback observes committed transitions only;
    it cannot supply a decision or substitute an effect.
    Metrics cover work during this call only, not previously cached inference.
    Counters with no recorded work may be absent from the report.
    """
    if type(rounds) is not int or rounds < 0:
        raise ValueError("invalid activation budget")
    if game.spec.controller is None:
        raise ValueError("headless simulation requires a declared controller")
    state = game.initial_state()
    rng = Random(seed)
    commands, outcomes = Counter(), Counter()
    menus = admitted = 0
    start, cpu = perf_counter(), process_time()
    previous = game._plan.metrics
    metrics = Counter()
    game._plan.metrics = metrics
    try:
        while state.revision < rounds and not game.finished(state):
            actor = game.current_controller(state)
            menu = game.decisions(state, actor)
            menus += 1
            admitted += len(menu)
            if not menu:
                raise ValueError("scheduled agent has no admissible decision: " + actor)
            decision = game.autonomous_choice(state, menu, rng=rng)
            state, event = game.execute(state, decision, rng=rng)
            commands[decision.name] += 1
            outcomes[event.outcome] += 1
            if on_step is not None:
                on_step(event)
        finished = game.finished(state)
    finally:
        game._plan.metrics = previous
    elapsed = perf_counter() - start
    cpu = process_time() - cpu
    report = {
        "seed": seed, "activations": state.revision,
        "finished": finished, "menus": menus, "admitted": admitted,
        "commands": dict(sorted(commands.items())),
        "outcomes": dict(sorted(outcomes.items())),
        "inference": dict(sorted(metrics.items())),
        "cpu_s": cpu, "elapsed_s": elapsed,
        "history": game.paths.graph_size(),
        "final_digest": digest(state),
    }
    return state, report
