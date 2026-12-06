"""Whole-workload benchmarks; no third-party dependencies."""
import argparse
from collections import Counter
import cProfile
import json
from pathlib import Path
import platform
import pstats
from random import Random
from statistics import median
from time import perf_counter

from petrell import Atom, Component, Game, Network, parallel_policy, parse

ROOT = Path(__file__).resolve().parents[1]
PLAYERS = ('barbarian', 'cleric', 'fighter', 'monk', 'paladin', 'ranger', 'rogue', 'wizard')


def replay(scenario, players, script, winner, rounds):
    root = ROOT / 'examples' / scenario
    brain = parse((root / 'brain.pmr').read_text(encoding='utf-8'))
    game = Game(parse((root / 'world.pmr').read_text(encoding='utf-8')), dict.fromkeys(players, brain))
    commands = iter(map(int, (root / script).read_text().split()))
    rng = Random(0)
    t = perf_counter()
    waves = game.world_phase(100, rng.choice)
    initial = perf_counter() - t
    durations = []

    def select(player, state, options):
        n = next(commands)
        assert 0 <= n <= len(options)
        return options[n - 1] if n else None

    for _ in range(rounds):
        t = perf_counter()
        waves += game.round(select, select_world=rng.choice)
        durations.append(perf_counter() - t)
    assert next(commands, None) is None
    assert game.state('world')[Atom('winner', (winner,))] == 1
    assert all(game.state(p)[Atom('game_over', (winner,))] == 1 for p in players)
    assert not game.options('world') and not any(game.options(p) for p in players)
    return durations, dict(unit='round', waves=waves, initial_ms=1000*initial,
                           facts=sum(sum(game.state(n).values()) for n in game.network.names))


def transit(nodes, clients, cycles=4):
    """Dispatch simultaneous route queries while a central bridge opens/closes."""
    middle = nodes // 2
    names = tuple(f'client{i:03}' for i in range(clients))
    targets = {n: (nodes-1 if i % 2 == 0 else middle-1) for i, n in enumerate(names)}
    road = ''.join(f'road({i},{i+1}).\n' for i in range(nodes-1) if i != middle-1)
    world = parse(road + f'''
bridge({middle-1},{middle}). open(). origin(). beyond({nodes-1}).
arc(X,Y) :- road(X,Y).
arc(X,Y) :- bridge(X,Y), open().
reachable(0) :- origin().
reachable(Y) :- reachable(X), arc(X,Y).
far(D) :- beyond(D).
shut() :- closed().
recv("controller","close"), open() -> closed().
recv("controller","open"), closed() -> open().
recv(P,"query",D), reachable(D) -> send(P,"route","yes").
recv(P,"query",D), far(D), shut() -> send(P,"route","no").
''')
    controller = parse('opening(). opening() -> closing(), send("world","close"). '
                       'closing() -> opening(), send("world","open").')
    docs = {'world': Component(world, parallel_policy()), 'controller': controller}
    for name, target in targets.items():
        docs[name] = parse(f'ready(). ready() -> send("world","query",{target}). '
                           'recv("world","route",R) -> ready(), result(R).')
    net = Network(docs, {(n, 'world') for n in names + ('controller',)} |
                  {('world', n) for n in names})
    durations = []
    for cycle in range(cycles):
        t = perf_counter()
        net.superstep(('controller',))
        net.superstep(('world',))
        net.superstep(names)
        net.superstep(('world',))
        net.superstep(names)
        durations.append(perf_counter() - t)
        for name, target in targets.items():
            state = net.state(name)
            no = cycle // 2 + 1 if target == nodes-1 else 0
            assert state[Atom('result', ('no',))] == no
            assert state[Atom('result', ('yes',))] == cycle + 1 - no
            assert state[Atom('ready')] == 1
    return durations, dict(unit='dispatch cycle', queries=cycles*clients, barriers=net.epoch,
                           nodes=nodes, clients=clients)


def relay(nodes, parcels, hops=4):
    """Circulate distinct parcels through a ring of communicating components."""
    names = tuple(f'n{i:03}' for i in range(nodes))
    docs = {}
    for i, name in enumerate(names):
        prev, nxt = names[(i-1) % nodes], names[(i+1) % nodes]
        text = ''.join(f'parcel({i*parcels+j}).\n' for j in range(parcels))
        text += f'parcel(X) -> send("{nxt}","parcel",X).\n'
        text += f'recv("{prev}","parcel",X) -> send("{nxt}","parcel",X).\n'
        docs[name] = Component(parse(text), parallel_policy())
    net = Network(docs, {(n, names[(i+1) % nodes]) for i, n in enumerate(names)})
    durations = []
    for _ in range(hops):
        t = perf_counter()
        net.superstep()
        durations.append(perf_counter() - t)
    for i, name in enumerate(names):
        origin = (i-hops) % nodes
        prev = names[(i-1) % nodes]
        assert net.state(name) == Counter(Atom('recv', (prev, 'parcel', origin*parcels+j))
                                          for j in range(parcels))
    return durations, dict(unit='barrier', messages=nodes*parcels*hops, nodes=nodes, parcels=parcels)


CASES = {
    'observatory': lambda: replay('observatory', ('alice', 'bob'), 'runthroughs/cooperative.txt', 'alice', 11),
    'melee': lambda: replay('melee', PLAYERS, 'runthrough.txt', 'fighter', 13),
    'transit-16': lambda: transit(16, 8),
    'transit-32': lambda: transit(32, 16),
    'transit-64': lambda: transit(64, 32),
    'transit-long': lambda: transit(64, 8),
    'transit-busy': lambda: transit(16, 32),
    'relay-8': lambda: relay(8, 16),
    'relay-32': lambda: relay(32, 32),
    'relay-wide': lambda: relay(32, 16),
    'relay-busy': lambda: relay(8, 32),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases', nargs='*', metavar='CASE', help=', '.join(CASES))
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--profile', action='store_true', help='separate profiled run (not timed)')
    args = parser.parse_args()
    if args.repeat < 1 or set(args.cases) - CASES.keys():
        parser.error('invalid case or repeat count')
    print(json.dumps({'python': platform.python_version(), 'platform': platform.platform()}), flush=True)
    for name in args.cases or CASES:
        totals, latencies, initial = [], [], []
        for _ in range(args.repeat):
            t = perf_counter()
            durations, info = CASES[name]()
            totals.append(perf_counter() - t)
            latencies.extend(durations)
            if 'initial_ms' in info:
                initial.append(info.pop('initial_ms'))
        if initial:
            info['initial_median_ms'] = median(initial)
        print(json.dumps(dict(info, case=name, units=len(durations), total_s=totals,
                              median_s=median(totals), unit_median_ms=1000*median(latencies),
                              unit_max_ms=1000*max(latencies))), flush=True)
        if args.profile:
            profile = cProfile.Profile()
            profile.runcall(CASES[name])
            pstats.Stats(profile).strip_dirs().sort_stats('cumulative').print_stats(30)
            pstats.Stats(profile).strip_dirs().sort_stats('tottime').print_stats(20)


if __name__ == '__main__':
    main()
