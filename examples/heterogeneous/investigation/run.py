"""Proteus scout and Rosetta archive exchange explicitly scoped information."""
import json
from pathlib import Path

from petrell.proteus import load as load_proteus
from petrell.rosetta import load as load_rosetta
from petrell.mechanics_ports import proteus_port, rosetta_port
from petrell.mechanics_network import Network, Session, Selection


def build():
    here = Path(__file__).parent
    scout = proteus_port(load_proteus(here / "scout.proteus"))
    archive = rosetta_port(load_rosetta(here / "archive.json"),
        sends=[{"decision": "report", "destination": "scout", "topic": "result",
                "group": ["Identity"]}],
        receives=[{"sender": "scout", "topic": "clue", "group": ["Signal"]}])
    return Network({"scout": scout, "archive": archive},
                   [("scout", "archive", "clue"), ("archive", "scout", "result")])


def main():
    network = build()
    session = Session.start(network)
    session.act({"scout": Selection("scout", "send")})
    print(json.dumps(network.observe(session.state, "archive", "archivist")))
    session.act({"archive": Selection("archivist", "report")})
    print(json.dumps(network.observe(session.state, "scout", "scout")))


if __name__ == "__main__":
    main()
