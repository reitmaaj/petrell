"""Preserve the three original packages and routing from d5e7411 for tests."""
from pathlib import Path

from petrell.loader import load
from petrell.mechanics_network import Network
from petrell.mechanics_ports import proteus_port


def build():
    root = Path(__file__).resolve().parents[1] / 'fixtures' / 'legacy-treasure'
    players = ('alice', 'bob')
    ports = {name: proteus_port(load(root / f'{name}.json'))
             for name in (*players, 'world')}
    routes = [(p, 'world', 'take') for p in players]
    routes.extend(('world', p, topic) for p in players
                  for topic in ('treasure', 'won', 'lost'))
    return Network(ports, routes, automatic=('world',))
