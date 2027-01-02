"""Local two-player treasure race."""
import argparse
import random
import sys

from .mechanics import MechanicsError
from .mechanics_network import DEFER


def main(argv=None, *, read=input, write=print):
    cli = argparse.ArgumentParser(description="Play the Proteus treasure race")
    cli.add_argument("--seed", type=int, help="repeat the draw for simultaneous claims")
    args = cli.parse_args(argv)
    rng = random.Random(args.seed)

    def choose(name, actor, view, menu):
        status, message = view
        write(f"{actor}  {status}  {message}")
        numbers = {str(i): move for i, move in enumerate(menu, 1)}
        write("   ".join(f"{n}. {move}" for n, move in numbers.items()))
        write("0. defer   q. quit")
        while True:
            answer = read(f"{actor}> ").strip()
            if answer in ("q", "quit", ":quit"):
                return None
            if answer in ("0", "defer"):
                return DEFER
            if answer in numbers:
                return numbers[answer]
            if answer in menu:
                return answer
            write("Enter a listed number or decision, or q to quit.")

    try:
        from .treasure import build, play_round, start

        write("Preparing the Proteus reader and game...")
        net = build()
        state = start(net)
        while net.eligible(state):
            after = play_round(net, state, choose, rng.choice)
            if after is state:
                write("cancelled")
                return 0
            state = after
        write("finished")
        return 0
    except ImportError as exc:
        print(f"Proteus unavailable ({exc}). Put the checkout from proteus.rev "
              "on PYTHONPATH and retry.", file=sys.stderr)
    except (MechanicsError, OSError, ValueError) as exc:
        print(f"Cannot run the race ({exc})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
