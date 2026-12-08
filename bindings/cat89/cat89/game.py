"""Synchronous callback-defined game search with native providers.

The opaque C state handles carry Python immutable snapshots. No callback
may publish effects. This is a migration bridge, not a native interpreter.
"""
from dataclasses import dataclass
from math import isfinite

from ._native import ffi, lib
from .core import check, NotSupported


@dataclass(frozen=True)
class SearchResult:
    action: int
    value: object
    exact: bool
    nodes: object
    simulations: object


def has_openspiel():
    return bool(lib.petrell_cat89_has_openspiel())


def search_game(*, initial, root, player, actions, child, returns, evaluate,
                player_count, action_count, max_length, provider="native",
                depth=4, simulations=0, seed=0, prior=None, puct=False,
                exploration=0.0, min_utility=-1.0, max_utility=1.0,
                zero_sum=True):
    """Solve a finite deterministic game. Terminal player returns None.

    IDs are stable nonnegative integers. Successors must be immutable and
    independent of committed state. State handles and callbacks live only
    for this synchronous invocation.
    """
    providers = {"native": 0, "openspiel": 1, "mcts": 2}
    if provider not in providers:
        raise ValueError("unknown game search provider")
    if provider != "native" and not has_openspiel():
        raise NotSupported("OpenSpiel provider not built")
    for value in (player_count, action_count, max_length, depth, simulations, seed):
        if type(value) is not int or value < 0:
            raise ValueError("invalid game dimension or budget")
    if not isfinite(exploration) or exploration < 0:
        raise ValueError("invalid exploration constant")
    handles = {}
    callbacks = []
    failures = []

    def store(state):
        handle = ffi.new_handle(state)
        handles[handle] = handle
        return ffi.cast("cat89_game_state *", handle)

    def state(ptr):
        return ffi.from_handle(handles[ffi.cast("void *", ptr)])

    def status_callback(signature, function):
        def wrapped(*args):
            try:
                function(*args)
                return lib.CAT89_OK
            except BaseException as exc:
                if not failures:
                    failures.append(exc)
                return lib.CAT89_NOMEM if isinstance(exc, MemoryError) else lib.CAT89_CALLBACK
        cb = ffi.callback(signature, wrapped)
        callbacks.append(cb)
        return cb

    def init_cb(ctx, out):
        out[0] = store(initial)

    def release_cb(ctx, ptr):
        try:
            del handles[ffi.cast("void *", ptr)]
        except BaseException as exc:
            if not failures:
                failures.append(exc)

    def player_cb(ctx, ptr, out):
        p = player(state(ptr))
        if p is not None and (type(p) is not int or not 0 <= p < player_count):
            raise ValueError("invalid current player")
        out[0] = player_count if p is None else p

    def actions_cb(ctx, ptr, out, capacity, count):
        ids = tuple(actions(state(ptr)))
        if any(type(a) is not int or not 0 <= a < action_count for a in ids):
            raise ValueError("invalid action ID")
        if tuple(sorted(set(ids))) != ids:
            raise ValueError("action IDs must be unique and increasing")
        count[0] = len(ids)
        if out != ffi.NULL:
            if len(ids) > capacity:
                raise ValueError("action count changed")
            for i, a in enumerate(ids):
                out[i] = a

    def child_cb(ctx, ptr, action, out):
        out[0] = store(child(state(ptr), action))

    def scores(function, ptr, out, count):
        v = tuple(function(state(ptr)))
        if len(v) != count:
            raise ValueError("invalid utility vector")
        for i, x in enumerate(v):
            out[i] = float(x)

    def returns_cb(ctx, ptr, out, count):
        scores(returns, ptr, out, count)

    def eval_cb(ctx, ptr, out, count):
        scores(evaluate, ptr, out, count)

    def prior_cb(ctx, ptr, ids, count, out):
        values = tuple(prior(state(ptr), tuple(ffi.unpack(ids, count))))
        if len(values) != count:
            raise ValueError("invalid prior vector")
        for i, x in enumerate(values):
            out[i] = float(x)

    model = ffi.new("cat89_game *")
    model.player_count = player_count
    model.action_count = action_count
    model.max_length = max_length
    model.min_utility = min_utility
    model.max_utility = max_utility
    model.zero_sum = int(zero_sum)
    model.initial = status_callback("cat89_status(void *, cat89_game_state **)", init_cb)
    release = ffi.callback("void(void *, cat89_game_state *)", release_cb)
    callbacks.append(release)
    model.release = release
    model.player = status_callback(
        "cat89_status(void *, const cat89_game_state *, size_t *)", player_cb)
    model.actions = status_callback(
        "cat89_status(void *, const cat89_game_state *, cat89_game_action *, size_t, size_t *)",
        actions_cb)
    model.child = status_callback(
        "cat89_status(void *, const cat89_game_state *, cat89_game_action, cat89_game_state **)",
        child_cb)
    score_sig = "cat89_status(void *, const cat89_game_state *, double *, size_t)"
    model.returns = status_callback(score_sig, returns_cb)
    problem = ffi.new("cat89_game_search_problem *")
    problem.game = model
    root_ptr = store(root)
    problem.root = root_ptr
    problem.evaluate = status_callback(score_sig, eval_cb)
    if prior is not None:
        problem.prior = status_callback(
            "cat89_status(void *, const cat89_game_state *, const cat89_game_action *, size_t, double *)",
            prior_cb)
    options = ffi.new("cat89_game_search_options *", {
        "depth": depth, "simulations": simulations, "seed": seed,
        "mcts_puct": int(puct), "mcts_exploration": exploration})
    result = ffi.new("cat89_game_search_result *")
    status = lib.petrell_cat89_game_search(problem, providers[provider], options, result)
    del handles[ffi.cast("void *", root_ptr)]
    if failures:
        raise failures[0]
    if handles:
        raise RuntimeError("native search leaked state handles")
    check(status)
    return SearchResult(int(result.action), float(result.value) if result.has_value else None,
                        bool(result.exact), int(result.nodes) if result.has_nodes else None,
                        int(result.simulations) if result.has_simulations else None)
