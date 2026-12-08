"""Read-only, centralized grain redistribution benchmark on real snapshots.

All flow construction and numerical optimization run through libcat89.
The planner does not issue game commands, modify state, or assume actors
possess global knowledge. Capacity and reserve horizon are experimental
parameters, not new game rules.
"""
import argparse
from dataclasses import dataclass
import json
from time import perf_counter

from cat89 import FlowArc, NetworkFlow, has_highs
from petrell.categorical import Game
from petrell.categorical.simulation import digest, simulate

from ..generate import configuration, specification
from .accounting import World


@dataclass(frozen=True)
class ReliefModel:
    balances: tuple
    arcs: tuple
    shortage_arcs: tuple
    demand: int


def relief_model(spec, state, *, reserve_days=4, road_capacity=8, integral=False):
    if reserve_days < 1 or road_capacity < 1:
        raise ValueError("positive reserve days and capacity required")
    world = World(spec)
    get = world.get
    regions = tuple(spec.types["Region"])
    settlements = tuple(spec.types["Settlement"])
    index = {z: i for i, z in enumerate(regions)}
    supply = len(regions)
    arcs = []
    deficits = []
    balances = [0] * (len(regions) + 1)
    for s in settlements:
        z = index[get(state, "settlement_region", s)]
        a = get(state, "settlement_agent", s)
        pop = int(get(state, "population", s))
        target = reserve_days * ((pop + 1) // 2)
        stock = int(get(state, "stock", a, "grain"))
        if stock > target:
            arcs.append(FlowArc(supply, z, stock - target, 0, integral=integral))
        elif stock < target:
            deficits.append((z, target - stock))
    for road in spec.types["Road"]:
        if road != "no_road" and get(state, "road_open", road):
            a = index[get(state, "source", road)]
            b = index[get(state, "target", road)]
            arcs.append(FlowArc(a, b, road_capacity, 1, integral=integral))
    # Every demand gets its own node. An artificial shortage arc guarantees
    # feasibility without inventing delivered grain. A penalty larger than
    # the maximum aggregate road cost implements lexicographic relief first.
    penalty = 1 + sum(a.capacity * a.cost for a in arcs)
    shortage = []
    demand = sum(n for _, n in deficits)
    balances[supply] = -demand
    for z, n in deficits:
        sink = len(balances)
        balances.append(n)
        arcs.append(FlowArc(z, sink, n, 0, integral=integral))
        shortage.append(len(arcs))
        arcs.append(FlowArc(supply, sink, n, penalty, integral=integral))
    return ReliefModel(tuple(balances), tuple(arcs), tuple(shortage), demand)


def benchmark(size, *, days, world_seed, seed, snapshot_rounds, reserve_days,
              road_capacity, repeats, integral, closed_roads=(), failed_harvests=()):
    if not has_highs():
        raise RuntimeError("rebuild bindings with WITH_HIGHS=1")
    if repeats < 1 or snapshot_rounds < 0:
        raise ValueError("invalid repeat count or snapshot rounds")
    config = configuration(size, days=days, seed=world_seed,
                           closed_roads=closed_roads, failed_harvests=failed_harvests)
    game = Game.compile(specification(config, modular=False, phase=5))
    if snapshot_rounds:
        state, _ = simulate(game, rounds=snapshot_rounds, seed=seed)
    else:
        state = game.initial_state()
    before = digest(state)
    begin = perf_counter()
    model = relief_model(game.spec, state, reserve_days=reserve_days,
                         road_capacity=road_capacity, integral=integral)
    problem = NetworkFlow(model.balances, model.arcs)
    build_s = perf_counter() - begin
    begin = perf_counter()
    first = problem.solve()
    for _ in range(repeats - 1):
        next_solution = problem.solve()
        if (next_solution.status != first.status or
                next_solution.objective is None or first.objective is None or
                abs(next_solution.objective - first.objective) > 1e-6):
            raise RuntimeError("inconsistent repeated optimum")
    solve_s = perf_counter() - begin
    if first.status != "optimal":
        raise RuntimeError("relief optimization did not establish optimum")
    if digest(state) != before:
        raise RuntimeError("benchmark changed committed state")
    shortage = sum(first.flow[i] for i in model.shortage_arcs)
    return dict(size=size, days=days, world_seed=world_seed, seed=seed,
                snapshot_rounds=snapshot_rounds, snapshot_digest=before,
                reserve_days=reserve_days, road_capacity=road_capacity,
                integral=integral, nodes=len(model.balances),
                arcs=len(model.arcs), demand=model.demand, shortage=shortage,
                delivered=model.demand-shortage, objective=first.objective,
                build_s=build_s, solve_s=solve_s, repeats=repeats,
                solve_s_per_repeat=solve_s/repeats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=("miniature", "standard", "large", "stress"),
                        default="standard")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--world-seed", type=int, default=7)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--snapshot-rounds", type=int, default=0)
    parser.add_argument("--reserve-days", type=int, default=4)
    parser.add_argument("--road-capacity", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--integral", action="store_true")
    parser.add_argument("--closed-road", action="append", default=[])
    parser.add_argument("--failed-harvest", action="append", default=[])
    args = vars(parser.parse_args())
    args["closed_roads"] = args.pop("closed_road")
    args["failed_harvests"] = args.pop("failed_harvest")
    print(json.dumps(benchmark(**args), sort_keys=True))


if __name__ == "__main__":
    main()
