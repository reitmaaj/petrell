"""Compatibility API for the bundled protocol game."""
from pathlib import Path

from .loader import load_network
from .mechanics_network import play_round as _play_round, settle


GAME = Path(__file__).resolve().parents[1] / "examples/proteus/treasure/game.json"


def build(*, route=None):
    return load_network(GAME, route=route)


def start(net):
    return settle(net, net.initialize(), max_steps=1)


def play_round(net, state, choose, resolve, *, order=None):
    """Preserve the one-argument selector and the single automatic step bound."""
    select = None if resolve is None else lambda component, menu: resolve(menu)
    return _play_round(net, state, choose, select, order=order, max_steps=1)
