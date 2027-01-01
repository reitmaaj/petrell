"""Measure the pinned Nim workload in a fresh Linux process."""
import json
from pathlib import Path
import platform
import resource
from statistics import median
from time import perf_counter, process_time

from petrell.loader import load
from petrell.mechanics import Session


def measure():
    manifest = Path(__file__).resolve().parents[1] / "examples/proteus/nim/game.json"
    wall, cpu = perf_counter(), process_time()
    game = load(manifest)
    cold = perf_counter() - wall
    cold_cpu = process_time() - cpu
    warm = []
    for _ in range(5):
        start = perf_counter()
        same = load(manifest)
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
    return dict(python=platform.python_version(), system=platform.system(),
                cold_wall_s=cold, cold_cpu_s=cold_cpu, warm_median_s=median(warm),
                move_median_s=median(moves), peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
