"""Play a committed T move, verify the remaining graph, then run native M/Lambda."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from petrell.mechanics import Session
from petrell.proteus import Engine
from petrell.proteus_migration import migrate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", choices=("TM", "TL"), default="TM")
    args = parser.parse_args()
    src = Path(__file__).with_name("game.proteus").read_text(encoding="utf-8")
    initial = Engine(src)
    target = Engine(src, route=args.route, limit=8000000)
    session = Session.start(initial)
    session.act("white", "2")
    record = migrate(session, target, ("white", "black"))
    print(json.dumps(asdict(record), sort_keys=True))
    session.act("black", "2")
    session.act("white", "1")
    assert target.turn(session.state) is None
    print(json.dumps(target.observe(session.state, "white")))


if __name__ == "__main__":
    main()
