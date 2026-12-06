"""Static scenario assembly. All state evolution is in the PMR documents."""
from itertools import combinations
from pathlib import Path
import json
from petrell import Game, parse

ROOT = Path(__file__).resolve().parent
PLAYERS = ('east', 'west')
ROSTER = {
    'shield1': ('shield', 'bank'), 'shield2': ('shield', 'road'),
    'spear1': ('spear', 'north'), 'spear2': ('spear', 'south'),
    'archer': ('archer', 'bank'), 'scout': ('scout', 'road'),
}
SQUADS = tuple(f'{p}_{s}' for p in PLAYERS for s in ROSTER)
LEADERS = tuple(f'{p}_leader' for p in PLAYERS)
ACTORS = SQUADS + LEADERS
ROAD = ('west_road', 'west_bank', 'bridge', 'east_bank', 'east_road')
PLACES = ROAD + ('west_north', 'north_ford', 'east_north', 'west_south', 'south_ford', 'east_south')
EDGES = tuple(zip(ROAD, ROAD[1:])) + (
    ('west_bank', 'west_north'), ('west_north', 'north_ford'), ('north_ford', 'east_north'),
    ('east_north', 'east_bank'), ('west_bank', 'west_south'), ('west_south', 'south_ford'),
    ('south_ford', 'east_south'), ('east_south', 'east_bank'),
    ('west_road', 'west_north'), ('west_road', 'west_south'),
    ('east_road', 'east_north'), ('east_road', 'east_south'),
)
LIMIT = 20


def atom(name, *args):
    return name + '(' + ','.join(json.dumps(a) for a in args) + ')'


def facts(rows):
    return ''.join(atom(*row) + '.\n' for row in rows)


def tokens(name, actors):
    return ', '.join(atom(name, a) for a in actors)


def shared():
    rows = [('place', p) for p in PLACES] + [('edge', *e) for e in EDGES]
    rows += [('different', a, b) for a, b in combinations(PLACES, 2)]
    rows += [('rivals', 'east', 'west'), ('rivals', 'west', 'east')]
    rows += [('home', p, p + '_road') for p in PLAYERS]
    rows += [('member', p, p + '_' + s) for p in PLAYERS for s in ROSTER]
    rows += [('commandant', p, p + '_leader') for p in PLAYERS]
    rows += [('positive', n) for n in range(1, 6)]
    rows += [('morale', m) for m in range(1, 4)]
    rows += [('ammo_step', a, a-1) for a in range(1, 4)]
    rows += [('road_next', a, b) for a, b in zip(ROAD, ROAD[1:])]
    return facts(rows) + (ROOT / 'shared.pmr').read_text(encoding='utf-8') + '\n'


def world_source():
    rows = [('stage', 'observe', 1), ('wagon', ROAD[0])]
    rows += [('unit', p + '_' + s, p, k, p + '_' + loc, 5, 3, 3 if k == 'archer' else 0)
             for p in PLAYERS for s, (k, loc) in ROSTER.items()]
    rows += [('leader', p + '_leader', p, p + '_road') for p in PLAYERS]
    rows += [('look', a) for a in ACTORS + ('wagon',)]
    rows += [('not_exit', l) for l in ROAD[:-1]]
    rows += [('next_round', i, i+1) for i in range(1, LIMIT)] + [('last_round', LIMIT)]
    rows += [('strength_loss', n, d, max(0, n-d)) for n in range(6) for d in range(4)]
    rows += [('morale_loss', m, d, max(0, m-d)) for m in range(4) for d in range(4)]
    rows += [('morale_gain', m, r, min(3, m+r)) for m in range(4) for r in (1, 2)]
    rows += [('strike_power', n, 2 if n >= 4 else 1) for n in range(1, 6)]
    rows += [('spear_power', n, 3 if n >= 4 else 2) for n in range(1, 6)]
    rows += [('bow_power', n, 2 if n >= 3 else 1) for n in range(1, 6)]
    rows += [('protection', k, f, kind, d, max(0, d-int(f == 'brace')-int(k == 'shield' and kind == 'arrow')))
             for k in ('shield', 'spear', 'archer', 'scout') for f in ('open', 'brace')
             for kind in ('steel', 'arrow') for d in range(1, 4)]
    text = facts(rows) + '\n' + shared() + (ROOT / 'world.pmr').read_text(encoding='utf-8') + '\n'
    for p, q in (('east', 'west'), ('west', 'east')):
        text += f'clear("{p}",L) :- ' + ', '.join(f'absent("{q}_{s}",L)' for s in ROSTER) + '.\n'
        text += f'empty_of("{p}",L) :- ' + ', '.join(f'absent("{p}_{s}",L)' for s in ROSTER) + '.\n'
    text += f'stage("observe",R), {tokens("done", ACTORS + ("wagon",))} -> stage("plan",R), {tokens("awaiting", ACTORS)}.\n'
    text += f'stage("plan",R), {tokens("done", ACTORS)} -> stage("act",R).\n'
    text += f'stage("act",R), {tokens("done", ACTORS)} -> stage("damage",R).\n'
    covers = ', '.join(f'posture("{s}",F{i})' for i, s in enumerate(SQUADS))
    text += f'stage("damage",R), {tokens("done", SQUADS)}, {covers} -> stage("rally",R).\n'
    text += f'stage("rally",R), {tokens("done", ACTORS)} -> stage("caravan",R).\n'
    text += f'stage("finish",R), wagon(L), continue_at(L), next(R,N) -> wagon(L), stage("observe",N), {tokens("look", ACTORS + ("wagon",))}.\n'
    return text


def brain_source():
    return shared() + (ROOT / 'brain.pmr').read_text(encoding='utf-8')


def load_game():
    return Game(parse(world_source()), dict.fromkeys(PLAYERS, parse(brain_source())))
