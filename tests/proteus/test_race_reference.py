"""Compare every barrier, including states hidden by round settlement."""
from collections import Counter, deque
from itertools import product
import json
import unittest

import reference_race
from petrell import treasure
from petrell.mechanics import MechanicsError
from petrell.mechanics_network import DEFER, Selection


def submissions(net, state):
    active = net.eligible(state)
    if not active:
        return
    domains = []
    for name in active:
        menu = net.decisions(state, name, name)
        options = [Selection(name, item) for item in menu]
        if name not in net.automatic:
            options.append(DEFER)
        domains.append(options)
    for choices in product(*domains):
        yield dict(zip(active, choices))


class RaceReferenceTests(unittest.TestCase):
    def inspect(self, net, state):
        result = [net.eligible(state)]
        for name in net.names:
            for viewer in (*net.names, 'unknown'):
                if viewer != name:
                    self.assertEqual(net.observe(state, name, viewer), [])
                    self.assertEqual(net.decisions(state, name, viewer), ())
            result.append((net.turn(state, name), net.observe(state, name, name),
                           net.decisions(state, name, name)))
        return result

    def step(self, net, state, batch):
        messages = [(n, net.ports[n].step(net.local(state, n), sel)[1])
                    for n, sel in batch.items() if sel is not DEFER]
        after = net.advance(state, batch)
        self.assertEqual(after.epoch, state.epoch + 1)
        return messages, after

    def compare(self, old, new, fresh):
        self.assertEqual((old.names, old.channels, old.automatic),
                         (new.names, new.channels, new.automatic))
        pending = deque([(old.initialize(), new.initialize())])
        forward, inverse = {}, {}
        counts = Counter()
        while pending:
            x, y = pending.popleft()
            self.assertEqual(x.epoch, y.epoch)
            self.assertEqual(inverse.setdefault(y.states, x.states), x.states)
            if x.states in forward:
                self.assertEqual(forward[x.states], y.states)
                continue
            forward[x.states] = y.states
            restored = fresh.restore(json.loads(json.dumps(new.snapshot(y))))
            self.assertEqual(y, restored)
            self.assertEqual(self.inspect(old, x), self.inspect(fresh, restored))
            active = old.eligible(x)
            kind = 'auto' if active == ('world',) else 'settled'
            counts[kind] += 1
            counts['terminal'] += int(not active)
            for batch in submissions(old, x):
                out, a = self.step(old, x, batch)
                other, b = self.step(fresh, restored, batch)
                self.assertEqual(out, other)
                pending.append((a, b))
                counts[kind + '_edges'] += 1
        self.assertEqual((len(forward), len(inverse)), (30, 30))
        self.assertEqual(counts, dict(auto=10, settled=20, terminal=5,
                                      auto_edges=11, settled_edges=53))

    def test_all_barriers(self):
        old = reference_race.build()
        new = treasure.build()
        self.compare(old, new, treasure.build())
        for route in ("TM", "TL"):
            with self.subTest(route=route):
                checked = treasure.build(route=route)
                self.compare(old, checked, checked)

        offered = treasure.start(old)
        pending = old.advance(offered, {p: Selection(p, 'take') for p in ('alice', 'bob')})
        for state in (old.initialize(), offered, pending):
            with self.assertRaisesRegex(MechanicsError, "snapshot"):
                new.restore(old.snapshot(state))
