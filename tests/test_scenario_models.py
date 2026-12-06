"""Independent scenario models and adversarial full-game integration paths."""
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
import unittest

from petrell import Atom, Game, parse
from examples.melee.__main__ import load_game, PLAYERS, ROOT as MELEE


ROOT = Path(__file__).resolve().parents[1] / 'examples'
CAPS = dict(zip(PLAYERS, (6, 5, 6, 5, 6, 5, 4, 4)))
START = dict(zip(PLAYERS, ('north', 'south', 'west', 'east', 'south', 'north', 'west', 'east')))
LINKS = (('north', 'rampart'), ('south', 'gatehouse'), ('west', 'courtyard'),
         ('east', 'courtyard'), ('courtyard', 'gatehouse'), ('courtyard', 'rampart'),
         ('gatehouse', 'tower'), ('rampart', 'tower'))
NEIGHBORS = defaultdict(set)
for left, right in LINKS:
    NEIGHBORS[left].add(right)
    NEIGHBORS[right].add(left)


def melee_bodies(game):
    result = {}
    for atom, count in game.state('world').items():
        if atom.name == 'body':
            p, klass, loc, hp, charge = atom.args
            if count != 1 or p in result or klass != p:
                raise AssertionError('invalid roster')
            result[p] = (loc, hp, charge)
    return result


def melee_menu(options):
    menu = {}
    for transition in options:
        actions = [a.args[3:] for a in transition.rhs if a.name == 'send' and a.args[:2] == ('world', 'act')]
        if len(actions) != 1 or actions[0] in menu:
            raise AssertionError('invalid action menu')
        menu[actions[0]] = transition
    return menu


def legal_actions(bodies, p):
    """Ordinary Python reference, not a PMR or Datalog implementation."""
    loc, hp, charge = bodies[p]
    result = {('wait', 'self')}
    if hp == 0:
        return result
    near = NEIGHBORS[loc] | {loc}
    two = {z for y in NEIGHBORS[loc] for z in NEIGHBORS[y]} - {loc}
    result |= {('move', dst) for dst in NEIGHBORS[loc]}
    rivals = {q for q in bodies if q != p and bodies[q][1] > 0}
    here = {q for q in rivals if bodies[q][0] == loc}
    result |= {('strike', q) for q in here}
    if loc == 'tower':
        result.add(('raise', 'flag'))
    if not charge:
        return result
    if p == 'barbarian':
        result |= {('rage', q) for q in here}
    elif p == 'cleric':
        result |= {('heal', q) for q in here | {p}}
    elif p == 'fighter':
        result.add(('second_wind', 'self'))
    elif p == 'monk':
        result |= {('dash', dst) for dst in two}
    elif p == 'paladin':
        result |= {('smite', q) for q in here}
    elif p == 'ranger':
        result |= {('shoot', q) for q in rivals if bodies[q][0] in near}
    elif p == 'rogue' and loc in ('west', 'tower'):
        result.add(('sneak', 'west' if loc == 'tower' else 'tower'))
    elif p == 'wizard':
        result |= {('firebolt', q) for q in rivals if bodies[q][0] in near | two}
    return result


def simulate_round(bodies, choices):
    moved = dict(bodies)
    damage, healing = Counter(), Counter()
    claimants = set()
    costs = {'rage': 3, 'shoot': 2, 'firebolt': 3, 'smite': 2, 'strike': 1}
    for p, (act, target) in choices.items():
        if (act, target) not in legal_actions(bodies, p):
            raise AssertionError('illegal reference action')
        loc, hp, charges = bodies[p]
        if act not in ('move', 'wait', 'strike', 'raise'):
            charges -= 1
        if act in ('move', 'dash', 'sneak'):
            loc = target
        if act in costs:
            damage[target] += costs[act]
        if act == 'heal':
            healing[target] += 3
        elif act == 'second_wind':
            healing[p] += 2
        elif act == 'smite':
            healing[p] += 1
        elif act == 'raise':
            claimants.add(p)
        moved[p] = (loc, hp, charges)
    final = {}
    for p, (loc, hp, charges) in moved.items():
        hp = max(0, hp-damage[p])
        if hp:
            hp = min(CAPS[p], hp+healing[p])
        final[p] = (loc, hp, charges)
    occupants = {p for p, (loc, hp, _) in final.items() if loc == 'tower' and hp}
    winner = next(iter(occupants & claimants)) if len(occupants) == 1 and occupants & claimants else None
    return final, winner


class MeleeModelTests(unittest.TestCase):
    def run_model(self, game, initial, choose, seed):
        state = dict(initial)
        game.world_phase(100)
        rng = Random(seed)
        self.assertEqual(melee_bodies(game), state)
        for rnd in range(1, 17):
            selections = {}

            def select(p, local, options):
                menu = melee_menu(options)
                self.assertEqual(set(menu), legal_actions(state, p))
                self.assertEqual(melee_bodies(game), state)
                self.assertIn(Atom('recv', ('world', 'turn', rnd, p, p, *state[p])), local)
                for q in PLAYERS:
                    self.assertIn(Atom('recv', ('world', 'status', rnd, q, q, *state[q])), local)
                self.assertEqual(sum(n for a, n in local.items() if a.name == 'recv' and a.args[1] == 'turn'), 1)
                action = choose(rnd, p, state, menu)
                selections[p] = action
                return menu[action]

            game.round(select, select_world=rng.choice)
            self.assertEqual(set(selections), set(PLAYERS))
            state, winner = simulate_round(state, selections)
            self.assertEqual(melee_bodies(game), state)
            self.assertFalse(game.options('world'))
            world = game.state('world')
            self.assertFalse(any(a.name in ('impact', 'mend', 'intent', 'claim', 'recv') for a in world))
            result = winner or ('draw' if rnd == 16 else None)
            if result:
                terminal = Atom('draw') if result == 'draw' else Atom('winner', (result,))
                self.assertEqual(world[terminal], 1)
                self.assertNotIn(Atom('flag'), world)
                for p in PLAYERS:
                    self.assertEqual(len(game.options(p)), 1)
                game.round(lambda p, s, opts: opts[0])
                for p in PLAYERS:
                    self.assertEqual(game.state(p)[Atom('game_over', (result,))], 1)
                    self.assertFalse(game.options(p))
                return rnd, result, state
            self.assertIn(Atom('flag'), world)
            self.assertIn(Atom('stage', ('plan', rnd+1)), world)
        self.fail('game did not terminate')

    def test_seeded_random_full_games_against_independent_model(self):
        initial = {p: (START[p], CAPS[p], 2) for p in PLAYERS}
        for seed in range(5):
            rng = Random(400+seed)
            with self.subTest(seed=seed):
                self.run_model(load_game(), initial, lambda rnd, p, s, menu: rng.choice(sorted(menu)), seed)

    def test_rogue_wins_without_defeating_everyone(self):
        initial = {p: (START[p], CAPS[p], 2) for p in PLAYERS}

        def choose(rnd, p, s, menu):
            if p == 'rogue':
                return ('sneak', 'tower') if rnd == 1 else ('raise', 'flag')
            return ('wait', 'self')

        rnd, winner, final = self.run_model(load_game(), initial, choose, 2)
        self.assertEqual((rnd, winner), (2, 'rogue'))
        self.assertEqual(sum(hp > 0 for _, hp, _ in final.values()), 8)

    def test_mutual_lethal_attacks_and_no_revival(self):
        initial = {p: ('tower', 1 if p in ('fighter', 'ranger') else 0, 0) for p in PLAYERS}
        world = (MELEE / 'world.pmr').read_text(encoding='utf-8')
        for p in PLAYERS:
            old = f'body("{p}","{p}","{START[p]}",{CAPS[p]},2).'
            loc, hp, charge = initial[p]
            self.assertIn(old, world)
            world = world.replace(old, f'body("{p}","{p}","{loc}",{hp},{charge}).')
        game = Game(parse(world), dict.fromkeys(PLAYERS, parse((MELEE / 'brain.pmr').read_text(encoding='utf-8'))))

        def choose(rnd, p, s, menu):
            if rnd == 1 and p in ('fighter', 'ranger'):
                return ('strike', 'ranger' if p == 'fighter' else 'fighter')
            return ('wait', 'self')

        rnd, result, final = self.run_model(game, initial, choose, 9)
        self.assertEqual((rnd, result), (16, 'draw'))
        self.assertTrue(all(hp == 0 for _, hp, _ in final.values()))


class AdventureEdgeTests(unittest.TestCase):
    def load(self, directory=''):
        root = ROOT / directory
        return Game(parse((root / 'world.pmr').read_text(encoding='utf-8')),
                    dict.fromkeys(('alice', 'bob'), parse((root / 'brain.pmr').read_text(encoding='utf-8'))))

    def test_treasure_pass_is_explicit_choice(self):
        g = self.load()
        g.world_phase(100)
        g.round(lambda p, s, opts: opts[1])
        self.assertIn(Atom('treasure', ('cave',)), g.state('world'))
        for p in g.players:
            self.assertIn(Atom('passed'), g.state(p))
            self.assertFalse(g.options(p))

    def test_only_one_treasure_request(self):
        for winner in ('alice', 'bob'):
            g = self.load()
            g.world_phase(100)
            g.round(lambda p, s, opts: opts[0 if p == winner else 1])
            g.round(lambda p, s, opts: opts[0])
            self.assertIn(Atom('owns', (winner, 'cave')), g.state('world'))
            self.assertIn(Atom('owns', ('cave',)), g.state(winner))
            self.assertNotIn(Atom('treasure', ('cave',)), g.state('world'))

    def test_observatory_all_passes_preserve_private_observations(self):
        g = self.load('observatory')
        g.world_phase(100)
        before = {p: g.state(p) for p in ('world', *g.players)}
        for _ in range(10):
            self.assertEqual(g.round(lambda *args: None), 0)
        self.assertEqual({p: g.state(p) for p in before}, before)
        self.assertTrue(all(g.options(p) for p in g.players))

    def test_observatory_budget_fragmentation_replays_identically(self):
        root = ROOT / 'observatory'
        commands = list(map(int, (root / 'runthroughs' / 'cooperative.txt').read_text().split()))
        results = []
        for budget in (1, 2, 100):
            game = self.load('observatory')
            rng = Random(0)
            game.world_phase(budget, rng.choice)
            while game.options('world'):
                game.world_phase(budget, rng.choice)
            inputs = iter(commands)

            def choose(p, s, opts):
                n = next(inputs)
                return opts[n-1] if n else None

            while any(game.options(p) for p in game.players):
                game.round(choose, world_budget=budget, select_world=rng.choice)
                while game.options('world'):
                    game.world_phase(budget, rng.choice)
            self.assertIsNone(next(inputs, None))
            results.append({p: game.state(p) for p in ('world', *game.players)})
        self.assertEqual(results, [results[0]]*3)
