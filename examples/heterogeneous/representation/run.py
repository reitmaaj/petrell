"""Discover a reduced representation of the complete reachable Proteus Nim graph."""
import json
from pathlib import Path

from petrell.proteus import load
from petrell.representation import discover


def analyze():
    root = Path(__file__).resolve().parents[2]
    engine = load(root / "proteus/nim/game.proteus")

    def observation(e, state):
        return e.observe(state, "white")

    features = {
        "Actor": lambda e,s: observation(e,s)[0],
        "Pile": lambda e,s: str(len(observation(e,s)[1])),
        "Winner": lambda e,s: observation(e,s)[2] or "none",
    }
    return engine, discover(engine, engine.initialize(), features)


def main():
    engine, result = analyze()
    diagram = result.rosetta_diagram()
    print(json.dumps({"states": result.states, "edges": result.edges,
        "representations": [sorted(group) for group in result.representations]}))
    for group in result.representations:
        assert diagram.equivalent(group, ["NativeState"])
        codec = result.codec(tuple(group))
        state = engine.initialize()
        assert codec.decode(engine, codec.encode(engine, state)) == state


if __name__ == "__main__":
    main()
