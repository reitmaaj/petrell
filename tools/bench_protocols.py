"""Compare native Treasure Race preparation and complete, scripted games on Linux."""
import argparse
from collections import Counter
from contextlib import ExitStack
from importlib import import_module
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from proteus_bootstrap import core, internal

from petrell import loader, treasure
from tools.bench_positions import alternate_package, revision, summarize
from tools.bench_proteus import Stages


# Each pair gives Alice's and Bob's inputs. None means defer, "" means inactive.
PASS = ("decline", "decline")
CASES = {
    "decline": ([PASS], ("passed", "passed")),
    "simultaneous": ([("take", "take"), ("ack_win", "ack_loss")], ("owns", "missed")),
    "late": ([("take", None), ("ack_win", "take"), ("", "ack_loss")], ("owns", "missed")),
    "defer": ([(None, None)] * 3 + [PASS], ("passed", "passed")),
}


def load_sample():
    """Trace the same exclusive preparation stages in either checkout."""
    stages = Stages()
    run = core.run
    specialize = stages.wrap(run, "specialization")

    def instrument(program, *args, **kwargs):
        return (specialize if program is internal.S else run)(program, *args, **kwargs)

    # Restrict instrumentation to controller binding. The admission cache
    # fingerprints core.run during reader initialization.
    bind = loader.prepare_controller

    def prepare(*args, **kwargs):
        with patch.object(core, "run", instrument):
            return bind(*args, **kwargs)

    with ExitStack() as stack:
        stack.enter_context(patch.object(loader, "prepare_controller", prepare))
        stages.trace(stack)
        for obj, name, label in ((loader, "text_tree", "tree_conversion"),
                                 (loader.relations, "execute", "translation")):
            stack.enter_context(patch.object(obj, name, stages.wrap(getattr(obj, name), label)))
        start = perf_counter_ns()
        net = treasure.build()
        elapsed = perf_counter_ns() - start
    # The Nim tracer assigns this label to the enclosing prepare() call.
    # Its children now account for conversion, translation and specialization.
    for counter in (stages.times, stages.calls):
        if "tree_conversion_and_translation" in counter:
            counter["prepare_other"] = counter.pop("tree_conversion_and_translation")
    return net, dict(total_ms=elapsed / 1e6, calls=stages.calls,
                     stages_ms={k: v * 1e3 for k, v in stages.times.items()})


def worker(reloads):
    net, sample = load_sample()
    for _ in range(reloads):
        other, trace = load_sample()
        if net.identity != other.identity:
            raise RuntimeError("game identity changed on reload")
        if trace["calls"].get("admit_self_reader") or trace["calls"].get("admit_package_grammar"):
            raise RuntimeError("repeated admission in the same process")
        sample.setdefault("reload", []).append(trace)
    return sample


def fresh(root, cache, cold):
    env = dict(os.environ, PETRELL_ARTIFACT_CACHE=str(cache),
               PYTHONPATH=os.pathsep.join((str(root), str(Path(core.__file__).resolve().parents[1]))))
    cmd = [sys.executable, "-S", str(Path(__file__).resolve()), "--load", "0" if cold else "3"]
    raw = subprocess.check_output(cmd, cwd=root, env=env)
    sample = json.loads(raw)
    for name in ("admit_self_reader", "admit_package_grammar"):
        if sample["calls"].get(name, 0) != int(cold):
            raise RuntimeError(f"unexpected admission count for {name} in {root}")
    return sample


def play(api, net, defer, rounds):
    state = api.start(net)
    for pair in rounds:
        def choose(name, actor, view, menu):
            choice = pair[0 if name == "alice" else 1]
            return defer if choice is None else choice

        state = api.play_round(net, state, choose, lambda menu: menu[0])
    if net.eligible(state):
        raise RuntimeError("game did not finish")
    return state


def sample(game, case):
    rounds, expected = CASES[case]
    start = perf_counter_ns()
    state = play(*game, rounds)
    elapsed = perf_counter_ns() - start
    for name, result in zip(("alice", "bob"), expected):
        if game[1].observe(state, name, name) != [result, []]:
            raise RuntimeError(f"wrong outcome for {case} and {name}")
    return elapsed


def trace(game, case):
    """Count native T work separately, excluding final observation assertions."""
    calls = Counter()
    run = core.run

    def counted(program, request, limit):
        result = run(program, request, limit)
        calls["calls"] += 1
        calls["steps"] += result.steps
        return result

    with patch.object(core, "run", counted):
        play(*game, CASES[case][0])
    return calls


def prepare(api, cache):
    # Collect table sizes outside measured loads. The old race used role strings.
    module = import_module(api.__package__ + ".loader")
    defer = import_module(api.__package__ + ".mechanics_network").DEFER
    with patch.dict(os.environ, PETRELL_ARTIFACT_CACHE=str(cache)), \
            patch.object(module, "prepare_controller", wraps=module.prepare_controller) as bind:
        net = api.build()
    tables = {}
    for call in bind.call_args_list:
        config = call.args[1]
        if isinstance(config, list):
            name, _, rows = config
            tables[name] = dict(states=len(rows), actions=sum(len(row[2]) for row in rows),
                                receptions=sum(len(row[3]) for row in rows))
    return (api, net, defer), tables


def compare(baseline, games, loads, directory):
    root = Path(__file__).resolve().parents[1]
    pin = (root / "proteus.rev").read_text().strip()
    if (baseline / "proteus.rev").read_text().strip() != pin or revision(
            Path(core.__file__).resolve().parents[1]) != pin:
        raise ValueError("use the same pinned Proteus checkout for both versions")
    alternate_package(baseline)
    versions = {"before": (baseline, import_module("petrell_baseline.treasure")),
                "after": (root, treasure)}
    results = {name: {"cold": [], "warm": [], "reload": []} for name in versions}
    prepared = {}
    order = list(versions)
    for i in range(loads):
        for name in order:
            path, api = versions[name]
            cache = directory / f"{name}-{i}"
            results[name]["cold"].append(fresh(path, cache, True))
            warm = fresh(path, cache, False)
            results[name]["reload"].extend(warm.pop("reload"))
            results[name]["warm"].append(warm)
            if i == loads - 1:
                prepared[name], results[name]["tables"] = prepare(api, cache)
        order.reverse()
    for case in CASES:
        samples = {name: [] for name in versions}
        for name in order:
            sample(prepared[name], case)
        for _ in range(games):
            for name in order:
                samples[name].append(sample(prepared[name], case))
            order.reverse()
        for name in order:
            results[name][case] = dict(**summarize(samples[name]), **trace(prepared[name], case))
    return dict(python=sys.version, platform=platform.platform(), proteus=pin, results=results)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--load"]:
        print(json.dumps(worker(int(sys.argv[2]))))
        sys.exit()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", type=Path, required=True)
    cli.add_argument("--games", type=int, default=60, help="sessions per case and version")
    cli.add_argument("--loads", type=int, default=1, help="fresh cold/warm pairs per version")
    args = cli.parse_args()
    if min(args.games, args.loads) < 1:
        cli.error("--games and --loads must be positive")
    with TemporaryDirectory() as output:
        print(json.dumps(compare(args.baseline.resolve(), args.games, args.loads, Path(output)),
                         indent=2))
