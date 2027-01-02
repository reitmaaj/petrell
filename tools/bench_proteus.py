"""Measure the pinned Nim workload in a fresh Linux process."""
from collections import Counter
from contextlib import ExitStack
from functools import wraps
import argparse
import json
from pathlib import Path
import platform
import resource
from statistics import median
from time import perf_counter, process_time
from unittest.mock import patch

from petrell import loader
from petrell.admitted_cache import ArtifactCache
from petrell.mechanics import Session


class Stages:
    """Collect exclusive wall time without changing the loader's execution order."""

    def __init__(self):
        self.times = Counter()
        self.calls = Counter()
        self.children = []

    def wrap(self, function, label):
        @wraps(function)
        def timed(*args, **kwargs):
            name = label(*args, **kwargs) if callable(label) else label
            self.children.append(0.0)
            start = perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                elapsed = perf_counter() - start
                self.times[name] += elapsed - self.children.pop()
                self.calls[name] += 1
                if self.children:
                    self.children[-1] += elapsed
        return timed

    def trace(self, stack):
        functions = [
            (loader.Package, "open", "manifest_and_package_io"),
            (loader, "_inputs", "reader_dependency_fingerprint_and_assets"),
            (loader.system, "program", "construct_reader_program"),
            (loader.system, "build_request", "construct_admission_request"),
            (loader.Reader, "__init__", "reader_initialization_other"),
            (loader.Reader, "_admit", "admission_key_and_dispatch"),
            (loader.Reader, "_run", lambda _, operation, request: {
                "self-grammar": "admit_self_reader",
                "build": "admit_package_grammar",
                "read": "parse_and_replay_scenario",
            }[operation]),
            (ArtifactCache, "read", "persistent_read_and_validation"),
            (ArtifactCache, "write", "persistent_serialization_and_write"),
            (loader.Language, "__init__", "translator_selection_and_language_setup"),
            (loader.Language, "prepare", "tree_conversion_and_translation"),
            (loader, "prepare_controller", "controller_preparation"),
            (loader.Engine, "__init__", "engine_creation"),
        ]
        for owner, name, label in functions:
            stack.enter_context(patch.object(owner, name, self.wrap(getattr(owner, name), label)))


def measure(*, legacy=False):
    root = Path(__file__).resolve().parents[1]
    package = "tests/fixtures/configured-nim" if legacy else "examples/proteus/nim"
    manifest = root / package / "game.json"
    stages = Stages()
    with ExitStack() as stack:
        stages.trace(stack)
        wall, cpu = perf_counter(), process_time()
        game = loader.load(manifest)
        cold = perf_counter() - wall
        cold_cpu = process_time() - cpu
    warm = []
    for _ in range(5):
        start = perf_counter()
        same = loader.load(manifest)
        warm.append(perf_counter() - start)
        if same.identity != game.identity:
            raise RuntimeError("load identity changed")
    moves = []
    for _ in range(20):
        s = Session.start(game)
        for actor, choice in (("white", "2"), ("black", "2"), ("white", "1")):
            start = perf_counter()
            s.act(actor, choice)
            moves.append(perf_counter() - start)
        if game.turn(s.state) is not None or game.observe(s.state, "white")[2] != "white":
            raise RuntimeError("unexpected winner")
    return dict(package=package, python=platform.python_version(), system=platform.system(),
                cold_wall_s=cold, cold_cpu_s=cold_cpu, warm_median_s=median(warm),
                first_load_stages_s=dict(stages.times), first_load_stage_calls=dict(stages.calls),
                move_median_s=median(moves), peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--legacy", action="store_true", help="measure the old configured controller")
    print(json.dumps(measure(legacy=cli.parse_args().legacy), indent=2))
