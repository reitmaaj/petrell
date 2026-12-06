"""Independent reference mechanics and full games for the sixty-fighter scenario."""
from collections import Counter, defaultdict
from random import Random
import unittest
from examples.bridge.scenario import ACTORS, EDGES, LEADERS, LIMIT, PLAYERS, ROAD, ROOT, SQUADS, load_game, world_source, brain_source
from examples.bridge.__main__ import battlefield, order_menus, play, read_replay
from petrell import Atom, parse

NEIGHBORS = defaultdict(set)
for a, b in EDGES:
    NEIGHBORS[a].add(b)
    NEIGHBORS[b].add(a)


def legal(state, actor):
    units, leaders, wagon, winner = state
    result = {('wait', 'self')}
    if actor in leaders:
        p, loc = leaders[actor]
        near = NEIGHBORS[loc] | {loc}
        result |= {('move', d) for d in NEIGHBORS[loc]}
        result |= {('rally', s) for s, (owner, _, where, h, m, a) in units.items()
                   if owner == p and h and where in near}
        if p == 'west' and wagon in near:
            result.add(('escort', 'wagon'))
        return result
    p, kind, loc, hp, morale, ammo = units[actor]
    if not hp:
        return result
    result |= {('move', d) for d in NEIGHBORS[loc]} | {('regroup', 'self')}
    if kind == 'archer' and loc == p + '_road':
        result.add(('resupply', 'self'))
    if not morale:
        return result
    result.add(('brace', 'self'))
    near = NEIGHBORS[loc] | {loc}
    two = {z for y in NEIGHBORS[loc] for z in NEIGHBORS[y]} - {loc}
    if kind == 'scout':
        result |= {('dash', d) for d in two}
    for t, (owner, _, where, h, m, a) in units.items():
        if owner == p or not h or not m:
            continue
        if where == loc:
            result.add(('strike', t))
        if kind == 'spear' and where in near:
            result.add(('thrust', t))
        if kind == 'archer' and ammo and where in near | two:
            result.add(('volley', t))
    return result


def reference(state, orders, rnd):
    """Ordinary Python reference, independent of rule generation and PMR joins."""
    units, leaders, wagon, winner = state
    moved, commanders = dict(units), dict(leaders)
    damage, aid = Counter(), Counter()
    for actor, (action, target) in orders.items():
        assert (action, target) in legal(state, actor)
        if actor in leaders:
            if action == 'move':
                commanders[actor] = (leaders[actor][0], target)
            elif action == 'rally':
                aid[target] += 2
            continue
        p, kind, loc, hp, morale, ammo = units[actor]
        if action in ('move', 'dash'):
            loc = target
        elif action == 'regroup':
            aid[actor] += 1
        elif action == 'resupply':
            ammo = 3
        elif action in ('strike', 'thrust', 'volley'):
            if action == 'volley':
                raw = 2 if hp >= 3 else 1
                ammo -= 1
            else:
                raw = (2 if hp >= 4 else 1) + int(action == 'thrust')
            armor = int(orders[target][0] == 'brace') + int(action == 'volley' and units[target][1] == 'shield')
            damage[target] += max(0, raw - armor)
        moved[actor] = (p, kind, loc, hp, morale, ammo)
    for actor, (p, kind, loc, hp, morale, ammo) in moved.items():
        hp = max(0, hp-damage[actor])
        morale = max(0, morale-damage[actor])
        if hp:
            morale = min(3, morale+aid[actor])
        moved[actor] = (p, kind, loc, hp, morale, ammo)
    occupied = {(p, loc) for p, _, loc, hp, morale, _ in moved.values() if hp and morale}
    if orders['west_leader'][0] == 'escort':
        dest = ROAD[ROAD.index(wagon)+1]
        if ('east', wagon) not in occupied and ('east', dest) not in occupied and ('west', dest) in occupied:
            wagon = dest
    if ('east', wagon) in occupied and ('west', wagon) not in occupied:
        winner = ('east', 'capture')
    elif wagon == ROAD[-1]:
        winner = ('west', 'delivery')
    elif rnd == LIMIT:
        winner = ('east', 'deadline')
    return moved, commanders, wagon, winner


class BridgeTests(unittest.TestCase):
    def test_roster_and_geography(self):
        g = load_game()
        u, l, w, result = battlefield(g)
        self.assertEqual(len(u), 12)
        self.assertEqual(set(l), set(LEADERS))
        for p in PLAYERS:
            self.assertEqual(sum(v[3] for v in u.values() if v[0] == p), 30)
        self.assertEqual(w, 'west_road')
        self.assertIsNone(result)
        d = g.derived('world')
        self.assertIn(Atom('adjacent', ('north_ford', 'east_north')), d)
        self.assertIn(Atom('adjacent', ('south_ford', 'east_south')), d)
        self.assertEqual({a.args for a in d if a.name == 'road_to'}, set(zip(ROAD, ROAD[1:])))
        self.assertEqual(len(parse(world_source()).rules) > 30, True)
        self.assertEqual(len(parse(brain_source()).rules), 13)

    def replay(self, name, seed):
        g = load_game()
        prior = battlefield(g)
        trace = []
        def check(rnd, game, orders):
            nonlocal prior
            self.assertEqual(set(orders), set(ACTORS))
            prior = reference(prior, orders, rnd)
            self.assertEqual(battlefield(game), prior)
            trace.append(prior)
        count = play(g, replay=read_replay(ROOT / (name + '.json')), seed=seed,
                     write=lambda line: None, on_round=check)
        self.assertEqual(count, len(trace))
        self.assertFalse(g.options('world'))
        for p in PLAYERS:
            self.assertEqual(g.state(p)[Atom('game_over', prior[3])], 1)
            self.assertFalse(g.options(p))
        return trace

    def test_delivery_and_capture_replays_under_two_seeds(self):
        delivery = self.replay('delivery', 0)
        self.assertEqual(delivery, self.replay('delivery', 11))
        self.assertEqual(len(delivery), 10)
        self.assertEqual([x[2] for x in delivery], ['west_bank']*6 + ['bridge', 'east_bank', 'east_bank', 'east_road'])
        self.assertEqual(delivery[-1][3], ('west', 'delivery'))
        self.assertEqual(delivery[5][0]['east_scout'][3:5], (2, 0))
        self.assertEqual(delivery[6][0]['west_archer'][-1], 3)
        self.assertEqual(delivery[7][0]['east_scout'][4], 3)
        self.assertEqual(sum(v[3] for v in delivery[-1][0].values() if v[0] == 'west'), 11)
        capture = self.replay('capture', 0)
        self.assertEqual(capture, self.replay('capture', 11))
        self.assertEqual(len(capture), 5)
        self.assertEqual(capture[-1][2:], ('west_bank', ('east', 'capture')))
        self.assertGreater(sum(v[3] for v in capture[-1][0].values() if v[0] == 'west'), 0)

    def run_model(self, choose, seed=0):
        g = load_game()
        rng = Random(seed)
        g.world_phase(100, rng.choice)
        state = battlefield(g)
        for rnd in range(1, LIMIT+1):
            orders = {}
            def select(p, local, options):
                self.assertEqual(battlefield(g), state)  # all choices see the old world
                menus = order_menus(options)
                for actor, menu in menus.items():
                    self.assertEqual(set(menu), legal(state, actor))
                actor = min(menus)
                act = choose(rnd, actor, state, sorted(menus[actor]))
                orders[actor] = act
                return menus[actor][act]
            g.round(select, brain_budget=7, select_world=rng.choice)
            self.assertEqual(set(orders), set(ACTORS))
            state = reference(state, orders, rnd)
            self.assertEqual(battlefield(g), state)
            self.assertFalse(g.options('world'))
            self.assertFalse(any(a.name in ('intent', 'hit', 'aid', 'posture', 'recv', 'cart_order') for a in g.state('world')))
            if state[3] is not None:
                g.round(lambda p, s, opts: opts[0])
                self.assertTrue(all(not g.options(p) for p in PLAYERS))
                return rnd, state
        self.fail('game did not terminate')

    def test_random_games_against_reference(self):
        for seed in (2, 9):
            rng = Random(400+seed)
            self.run_model(lambda rnd, actor, state, menu: rng.choice(menu), seed)

    def test_all_wait_deadline(self):
        rnd, state = self.run_model(lambda *args: ('wait', 'self'))
        self.assertEqual(rnd, LIMIT)
        self.assertEqual(state[2:], ('west_road', ('east', 'deadline')))
        self.assertEqual(sum(v[3] for v in state[0].values()), 60)

    def test_escort_cannot_use_ford_and_unsupported_bridge(self):
        g = load_game()
        g.world_phase(100)
        # One escort step succeeds, but a scout taking the ford does not
        # supply a bridge escort. Neither side moves a squad onto the bridge.
        for orders in ({'west_leader': ('escort', 'wagon'), 'west_scout': ('dash', 'north_ford')},
                       {'west_leader': ('escort', 'wagon'), 'west_scout': ('move', 'east_north')}):
            def select(p, s, opts):
                menu = order_menus(opts)
                actor = min(menu)
                return menu[actor][orders.get(actor, ('wait', 'self'))]
            g.round(select, brain_budget=7)
        self.assertEqual(battlefield(g)[2], 'west_bank')
        self.assertEqual(battlefield(g)[0]['west_scout'][2], 'east_north')
        self.assertFalse(any(a.name == 'secured' and a.args == ('west', 'bridge') for a in g.derived('world')))

    def test_quit_discards_partial_order_round(self):
        g = load_game()
        initial = battlefield(g)
        commands = iter(('1', '1', 'q'))
        self.assertEqual(play(g, read=lambda prompt: next(commands), write=lambda line: None), 0)
        self.assertEqual(battlefield(g), initial)
        self.assertEqual(len(order_menus(g.options('east'))), 7)
        self.assertFalse(any(a.name == 'recv' for a in g.state('world')))


if __name__ == '__main__':
    unittest.main()
