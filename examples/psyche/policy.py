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


def decision_tiers(view):
    """Rank decisions using only the private brain's declarative pursuit view."""
    ranks = defaultdict(int)
    engaged = {a.args for a in view if a.name == "engaged"}
    for a in view:
        if a.name == "pursuit":
            goal, target, action, actor_target, rank = a.args
            if (goal, target) in engaged:
                key = action, actor_target
                ranks[key] = max(ranks[key], rank)
        elif a.name == "maintenance":
            action, target, rank = a.args
            ranks[action, target] = max(ranks[action, target], rank)
        elif a.name == "proposal" and not engaged:
            action, target, rank = a.args
            ranks[action, target] = max(ranks[action, target], 101 + rank)
        elif a.name == "idle_step" and not engaged:
            action, target, rank = a.args
            ranks[action, target] = max(ranks[action, target], rank)
    return ranks


def autonomous(game, seed=0):
    rng = {name: Random(seed + 1009 * i)
           for i, name in enumerate(game.players)}

    def select(name, state, options):
        forced = compulsory(options)
        if forced is not None:
            return forced
        view = game.network.derived_at(name, state)
        why = reasons(view)
        ranks = decision_tiers(view)
        best = max(ranks[decision_key(t)] for t in options)
        if best == 0:
            quiet = [t for t in options if decision_key(t)[0] in
                     ("wait", "eat", "rest", "forage")]
            candidates = quiet or list(options)
        else:
            candidates = [t for t in options if ranks[decision_key(t)] == best]
        scores = [score(why[decision_key(t)]) for t in candidates]
        top = max(scores)
        impulse = next(a.args[1] for a in state
                       if a.name == "trait" and a.args[0] == "impulsive")
        temperature = 1.0 + impulse / 5.0
        weights = [exp((s - top) / temperature) for s in scores]
        return rng[name].choices(candidates, weights=weights, k=1)[0]
    return select
