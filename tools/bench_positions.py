"""Compare the same Nim source before and after the position protocol change."""
import argparse
from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import platform
from statistics import median, quantiles
import subprocess
import sys
from time import perf_counter_ns

from proteus_bootstrap import core, relations

from petrell import loader, mechanics


MOVES = (('white', '2'), ('black', '2'), ('white', '1'))
NIM = Path('examples/proteus/nim/game.json')


def alternate_package(root):
    """Import the baseline under a separate name, sharing only Proteus."""
    spec = spec_from_file_location('petrell_baseline', root / 'petrell/__init__.py')
    package = module_from_spec(spec)
    sys.modules[spec.name] = package
    spec.loader.exec_module(package)
    from petrell_baseline import loader, mechanics
    return loader, mechanics.Session


def play(live, interactive):
    times = []
    for actor, choice in MOVES:
        start = perf_counter_ns()
        if interactive:
            if live.engine.turn(live.state) != actor:
                raise RuntimeError('unexpected turn')
            live.engine.observe(live.state, actor)
            if choice not in live.engine.decisions(live.state, actor):
                raise RuntimeError('missing choice')
        live.act(actor, choice)
        times.append(perf_counter_ns() - start)
    return times


def sample(engine, session, interactive):
    start = perf_counter_ns()
    live = session.start(engine)
    init = perf_counter_ns() - start
    decisions = play(live, interactive)
    total = perf_counter_ns() - start
    if engine.turn(live.state) is not None or engine.observe(live.state, 'white')[2] != 'white':
        raise RuntimeError('unexpected winner')
    return init, decisions, total


def requests(engine, session, program, interactive):
    """Count dispatches for three moves, excluding initialization and final checks."""
    execute = engine.execute
    calls = Counter()
    steps = Counter()
    live = session.start(engine)

    def count(request):
        operation = request[0]
        calls[operation] += 1
        result = execute(request)
        if engine.language == 'T':
            reference = core.run(program, request, engine.limit)
            if not core.tree_equal(result, reference.value):
                raise RuntimeError('native value differs from reference')
            steps[operation] += reference.steps
        return result

    engine.execute = count
    try:
        play(live, interactive)
    finally:
        engine.execute = execute
    return {'calls': dict(calls), 'direct_steps': dict(steps) if steps else None}


def summarize(values):
    p95 = quantiles(values, n=100, method='inclusive')[94] if len(values) > 1 else values[0]
    return {'n': len(values), 'median_ms': median(values) / 1e6,
            'p95_ms': p95 / 1e6, 'samples_ns': values}


def compare(configs, route, repetitions):
    engines = {}
    samples = defaultdict(lambda: defaultdict(list))
    for label, api, session, prepared in configs:
        engine = api.Engine(prepared, route=route, limit=8_000_000 if route else 1_000_000)
        engines[f'{label} {route or "T"}'] = (engine, session, relations.parts(prepared.native)[2])
        sample(engine, session, False)

    # Alternate which version runs first. Reverse workload order every two rounds.
    names = list(engines)
    for i in range(repetitions):
        for name in names if i % 2 == 0 else names[::-1]:
            engine, session, _ = engines[name]
            for interactive in (False, True) if i % 4 < 2 else (True, False):
                init, decisions, total = sample(engine, session, interactive)
                label = 'with_ui_queries' if interactive else 'commit'
                samples[name]['initialize'].append(init)
                samples[name][label].extend(decisions)
                samples[name][label + '_session'].append(total)

    results = {}
    for name, args in engines.items():
        row = {label: summarize(values) for label, values in samples[name].items()}
        row['commit_trace_221'] = requests(*args, False)
        row['client_trace_221'] = requests(*args, True)
        results[name] = row
    return results


def revision(root):
    return subprocess.check_output(['git', '-C', root, 'rev-parse', 'HEAD'], text=True).strip()


def measure(baseline, games, checked_games):
    root = Path(__file__).resolve().parents[1]
    pin = (root / 'proteus.rev').read_text(encoding='ascii').strip()
    if (baseline / 'proteus.rev').read_text(encoding='ascii').strip() != pin:
        raise ValueError('baseline and candidate require different Proteus revisions')
    dependency = Path(core.__file__).resolve().parents[1]
    if (dependency / '.git').exists() and revision(dependency) != pin:
        raise ValueError('Proteus checkout differs from proteus.rev')
    original, session = alternate_package(baseline)
    old = original.Package.open(baseline / NIM)
    new = loader.Package.open(root / NIM)
    if old.scenario != new.scenario:
        raise ValueError('baseline and candidate Nim rules differ')
    configs = []
    for label, api, client, package in (('before', original, session, old),
                                        ('after', loader, mechanics.Session, new)):
        prepared = api.Language(package, api.reader_service()).prepare(package.scenario)
        configs.append((label, api, client, prepared))
    results = compare(configs, None, games)
    if checked_games:
        for route in ('TM', 'TL'):
            results.update(compare(configs, route, checked_games))
    return {'python': sys.version, 'platform': platform.platform(),
            'baseline': revision(baseline), 'candidate_base': revision(root),
            'proteus': pin, 'results': results}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--baseline', required=True, type=Path)
    cli.add_argument('--games', type=int, default=60)
    cli.add_argument('--checked-games', type=int, default=0)
    args = cli.parse_args()
    if args.games < 1 or args.checked_games < 0:
        cli.error('games must be positive and checked games nonnegative')
    print(json.dumps(measure(args.baseline.resolve(), args.games, args.checked_games), indent=2))
