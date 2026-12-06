"""A bounded cognitive cycle inside the existing Game scheduler."""
from random import Random

from petrell import Atom, Game, parse
from .profiles import ACTORS, ROOT, brain
from .policy import autonomous, compulsory, decision_key

BRAIN_BUDGET = 24
WORLD_BUDGET = 32


def load_game():
    world = parse((ROOT / "world.pmr").read_text(encoding="utf-8"))
    game = Game(world, {name: brain(name) for name in ACTORS})
    game.world_phase(WORLD_BUDGET)
    return game


def verify_boundary(game):
    world = game.state("world")
    if game.options("world") or world[Atom("stage", ("act",))] != 1:
        raise RuntimeError("world failed to complete its turn")
    for p in ACTORS:
        local = game.state(p)
        if local[Atom("stage", ("await",))] != 1:
            raise RuntimeError("brain did not complete its turn: " + p + ": " + repr([a for a in local if a.name in ("stage", "focus", "thought", "choice")]))
        topics = [a.args[1] for a in local.elements() if a.name == "recv"]
        if sorted(topics) != ["report", "report", "report", "view"]:
            raise RuntimeError("incomplete observations: " + p + ": " + repr(topics) + "; world=" + repr([a for a in world if a.name in ("ready", "done", "recv", "stage", "body", "estate", "last", "crown")]))


def round_once(game, select, world_select=None):
    if world_select is None:
        world_select = lambda options: options[0]
    sent = set()
    def checked(name, state, options):
        chosen = select(name, state, options)
        if chosen is not None and any(a.name == "send" for a in chosen.rhs):
            if name in sent:
                raise RuntimeError("duplicate outward decision: " + name)
            sent.add(name)
        return chosen
    game.round(checked, world_budget=WORLD_BUDGET,
               select_world=world_select, brain_budget=BRAIN_BUDGET)
    verify_boundary(game)
    if sent != set(ACTORS):
        raise RuntimeError("missing outward decision")


def scripted(game, scripts, seed=0):
    """Select exact decisions where supplied; otherwise use autonomous policy."""
    queues = {p: iter(keys) for p, keys in scripts.items()}
    npc = autonomous(game, seed)

    def select(name, state, options):
        forced = compulsory(options)
        if forced is not None:
            return forced
        if name not in queues:
            return npc(name, state, options)
        try:
            wanted = next(queues[name])
        except StopIteration:
            return npc(name, state, options)
        matches = [t for t in options if decision_key(t) == wanted]
        if len(matches) != 1:
            raise ValueError("unavailable scripted choice: " + repr(wanted))
        return matches[0]
    return select


def public_actions(game):
    return tuple(sorted(a.args for a in game.state("world")
                        if a.name == "last"))


def seeded_world(seed):
    return Random(seed).choice
