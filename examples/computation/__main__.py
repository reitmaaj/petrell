import argparse
import json
from pathlib import Path

from petrell.computation.pmr import Binding, ComputationComponent
from petrell.computation.providers import standard_registry
from petrell.network import Network
from petrell.pmr import format_state, parse


def build(provider="highs"):
    root = Path(__file__).parent
    config = json.loads((root / "binding.json").read_text())
    config["provider"] = provider
    solver = ComputationComponent(standard_registry(), {
        ("world", "transport"): Binding.from_mapping(config),
    })
    world = parse((root / "world.pmr").read_text())
    return Network({"world": world, "solver": solver},
                   channels={("world", "solver"), ("solver", "world")})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("highs", "cp_sat", "z3"), default="highs")
    args = parser.parse_args()
    network = build(args.provider)
    for _ in range(3):
        network.superstep()
    print(format_state(network.state("world")))


if __name__ == "__main__":
    main()
