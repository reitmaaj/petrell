"""Selection, not simulation: no selector writes psychological state."""
from collections import defaultdict
from math import exp
from random import Random


def decision_key(transition):
    choices = [a.args for a in transition.rhs if a.name == "choice"]
    if len(choices) > 1:
        raise ValueError("multiple decision identities")
    return choices[0] if choices else None


def reasons(derived):
    result = defaultdict(dict)
    for a in derived:
        if a.name in ("support", "oppose"):
            action, target, reason, intensity = a.args
            key = (a.name, reason)
            bucket = result[action, target]
            # Multiple proofs for the same reason must not multiply its weight.
            bucket[key] = max(bucket.get(key, 0), intensity)
    return result


def score(bucket):
    return sum(i if kind == "support" else -i
               for (kind, _), i in bucket.items())


def compulsory(options):
    automatic = [t for t in options if decision_key(t) is None]
    if automatic:
        if len(automatic) != 1 or len(options) != 1:
            raise RuntimeError("ambiguous mandatory cognition")
        return automatic[0]
    return None


def autonomous(game, seed=0):
    rng = {name: Random(seed + 1009 * i)
           for i, name in enumerate(game.players)}

    def select(name, state, options):
        forced = compulsory(options)
        if forced is not None:
            return forced
        view = game.network.derived_at(name, state)
        why = reasons(view)
        scores = [score(why[decision_key(t)]) for t in options]
        top = max(scores)
        impulse = next(a.args[1] for a in state
                       if a.name == "trait" and a.args[0] == "impulsive")
        temperature = 1.0 + impulse / 2.0
        weights = [exp((s - top) / temperature) for s in scores]
        return rng[name].choices(options, weights=weights, k=1)[0]
    return select
