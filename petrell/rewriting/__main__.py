"""Symbolic terminal frontend for the optional Maude engine."""
import argparse
import json
from pathlib import Path
import random
import sys
from .engine import Engine, RewriteError, Scenario


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--human", default="all", help="all, none, or actor term")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--turns", type=int, default=100)
    parser.add_argument("--limit", type=int, default=256)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--verify", metavar="PREDICATE")
    parser.add_argument("--depth", type=int, default=8)
    parser.add_argument("--states", type=int, default=1000)
    args = parser.parse_args(argv)
    if args.turns < 0 or args.limit < 1 or args.depth < 0 or args.states < 1:
        parser.error("invalid execution bounds")
    if sum(x is not None for x in (args.journal, args.replay, args.verify)) > 1:
        parser.error("journal, replay and verify are mutually exclusive")
    try:
        engine = Engine(Scenario.load(args.scenario), seed=args.seed, limit=args.limit)
        if args.verify:
            result = engine.explore(args.verify, depth=args.depth, states=args.states)
            print(json.dumps(result, sort_keys=True))
            return {"exhausted": 0, "counterexample": 1, "bounded": 2}[result["status"]]
        if args.replay:
            with args.replay.open(encoding="utf-8") as journal:
                for line in journal:
                    engine.replay(json.loads(line))
            print("Replayed", engine.sequence, "transitions")
            return 0
        rng = random.Random(args.seed)
        journal = args.journal.open("x", encoding="utf-8") if args.journal else None
        try:
            for _ in range(args.turns):
                if engine.finished():
                    print("Finished: " + str(engine.observation()))
                    break
                actor = str(engine.actor())
                menu = engine.intentions()
                if not menu:
                    raise RewriteError("nonterminal state with no intentions")
                if args.human in ("all", actor):
                    print(actor + ": " + str(engine.observation()))
                    for index, action in enumerate(menu, 1):
                        print(f"{index}. {action}")
                    while True:
                        try:
                            value = input(actor + "> ").strip()
                        except (EOFError, KeyboardInterrupt):
                            return 0
                        if value in ("q", "quit"):
                            return 0
                        try:
                            selected = int(value) - 1
                        except ValueError:
                            continue
                        if 0 <= selected < len(menu):
                            break
                else:
                    selected = rng.randrange(len(menu))
                record = engine.step(selected)
                if journal:
                    journal.write(json.dumps(record, sort_keys=True) + "\n")
                    journal.flush()
            else:
                print("Finished: " + str(engine.observation()) if engine.finished()
                      else "Turn budget exhausted.")
        finally:
            if journal:
                journal.close()
        return 0
    except (RewriteError, OSError, ValueError, KeyError, TypeError) as exc:
        print("rewriting:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
