"""Wire the bundled treasure game and run one round at a time."""
from pathlib import Path

from .loader import load
from .mechanics import MechanicsError
from .mechanics_network import Network, Selection
from .mechanics_ports import proteus_port


PACKAGES = Path(__file__).resolve().parents[1] / "examples/proteus/treasure"
PLAYERS = ("alice", "bob")


def build():
    ports = {name: proteus_port(load(PACKAGES / f"{name}.json"))
             for name in (*PLAYERS, "world")}
    channels = [(player, "world", "take") for player in PLAYERS]
    channels.extend(("world", player, topic) for player in PLAYERS
                    for topic in ("treasure", "won", "lost"))
    return Network(ports, channels, automatic=("world",))


def _world_step(net, state, resolve):
    """The world acts once per announcement or batch of requests."""
    menu = net.decisions(state, "world", "world")
    if len(menu) == 1:
        decision = menu[0]
    elif menu and resolve is not None:
        decision = resolve(menu)
    else:
        raise MechanicsError("expected a forced world action or a tie input")
    after = net.advance(state, {"world": Selection("world", decision)})
    if net.turn(after, "world") is not None:
        raise MechanicsError("world still active after resolution")
    return after


def start(net):
    """Deliver the initial announcement before offering any decisions."""
    return _world_step(net, net.initialize(), None)


def play_round(net, state, choose, resolve, *, order=None):
    """Return a settled barrier. A cancelled submission preserves the old one.

    The caller records or replays the tie decision via resolve(menu). No
    random draws occur for forced actions. Acknowledgment needs another round.
    """
    if net.turn(state, "world") is not None:
        raise MechanicsError("expected a settled player barrier")
    staged = net.collect(state, choose, order=order)
    if net.turn(staged, "world") is not None:
        return _world_step(net, staged, resolve)
    return staged
