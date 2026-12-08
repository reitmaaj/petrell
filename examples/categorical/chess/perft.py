"""Native move-generation benchmark for the declarative chess model."""
import argparse
from time import perf_counter
from petrell.categorical.game import Game
from petrell.categorical.adversarial import Adversarial
from .generate import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--expanded-limit", type=int, default=0)
    args = parser.parse_args()
    start = perf_counter()
    game = Game.compile(build())
    ai = Adversarial(game)
    print("compile_seconds", perf_counter() - start)
    state = game.initial_state()
    for depth in range(1, args.depth + 1):
        start = perf_counter()
        n, expanded = ai.program.perft(state.values, state.revision, depth,
                                      expanded_limit=args.expanded_limit)
        elapsed = perf_counter() - start
        print("depth", depth, "leaves", n, "expanded", expanded,
              "seconds", round(elapsed, 6))


if __name__ == "__main__":
    main()
