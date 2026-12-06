"""Generate the declarative melee documents; no runtime game logic here."""
from itertools import combinations
from pathlib import Path


PLAYERS = ('barbarian', 'cleric', 'fighter', 'monk', 'paladin', 'ranger', 'rogue', 'wizard')
START = ('north', 'south', 'west', 'east', 'south', 'north', 'west', 'east')
HP = (6, 5, 6, 5, 6, 5, 4, 4)
PLACES = ('north', 'south', 'west', 'east', 'courtyard', 'gatehouse', 'rampart', 'tower')
EDGES = (('north', 'rampart'), ('south', 'gatehouse'), ('west', 'courtyard'),
         ('east', 'courtyard'), ('courtyard', 'gatehouse'), ('courtyard', 'rampart'),
         ('gatehouse', 'tower'), ('rampart', 'tower'))
LIMIT = 16


def atom(name, *args):
    return name + '(' + ','.join('"' + x + '"' if isinstance(x, str) else str(x) for x in args) + ')'


def facts(rows):
    return '\n'.join(atom(*row) + '.' for row in rows) + '\n'


def shared():
    rows = [('place', p) for p in PLACES] + [('edge', *e) for e in EDGES]
    rows += [('distinct_pair', a, b) for a, b in combinations(PLACES, 2)]
    rows += [('rival_pair', a, b) for a, b in combinations(PLAYERS, 2)]
    rows += [('life', n) for n in range(1, 7)] + [('spend', 1, 0), ('spend', 2, 1)]
    rows += [('shortcut', 'west', 'tower'), ('shortcut', 'tower', 'west')]
    return facts(rows) + '''
adjacent(X,Y) :- edge(X,Y).
adjacent(Y,X) :- edge(X,Y).
near(X,X) :- place(X).
near(X,Y) :- adjacent(X,Y).
distinct(X,Y) :- distinct_pair(X,Y).
distinct(Y,X) :- distinct_pair(X,Y).
two_steps(X,Z) :- adjacent(X,Y), adjacent(Y,Z), distinct(X,Z).
reach(X,Y) :- near(X,Y).
reach(X,Y) :- two_steps(X,Y).
rival(X,Y) :- rival_pair(X,Y).
rival(Y,X) :- rival_pair(X,Y).
healthy(H) :- life(H).
charge(E,E2) :- spend(E,E2).
secret(X,Y) :- shortcut(X,Y).
'''


def all_tokens(name):
    return ', '.join(atom(name, p) for p in PLAYERS)


def end_messages(result):
    return ', '.join('send("' + p + '","end",' + result + ')' for p in PLAYERS)


def world_source():
    rows = [('stage', 'observe', 1), ('flag',)]
    rows += [('body', p, p, l, h, 2) for p, l, h in zip(PLAYERS, START, HP)]
    rows += [('look', p) for p in PLAYERS]
    rows += [('outside', p) for p in PLACES if p != 'tower']
    rows += [('maxhp', p, h) for p, h in zip(PLAYERS, HP)]
    rows += [('level', h) for h in range(7)]
    rows += [('lower', h, max(0, h-1)) for h in range(7)]
    rows += [('higher', m, h, 0 if h == 0 else min(m, h+1))
             for m in sorted(set(HP)) for h in range(m+1)]
    rows += [('next_round', n, n+1) for n in range(1, LIMIT)] + [('last_round', LIMIT)]
    text = facts(rows) + '\n' + shared() + '''
phase(S) :- stage(S,N).
observing(N) :- stage("observe",N).
planning(N) :- stage("plan",N).
position(P,L) :- body(P,C,L,H,E).
standing(P) :- body(P,C,L,H,E), healthy(H).
down(P) :- body(P,C,L,0,E).
class_cap(C,M) :- maxhp(C,M).
damage(H,0,H) :- level(H).
damage(H,1,J) :- lower(H,J).
damage(H,2,J) :- lower(H,I), lower(I,J).
damage(H,3,J) :- lower(H,I), lower(I,K), lower(K,J).
healing(M,H,0,H) :- higher(M,H,J).
healing(M,H,1,J) :- higher(M,H,J).
healing(M,H,2,J) :- higher(M,H,I), higher(M,I,J).
healing(M,H,3,J) :- higher(M,H,I), higher(M,I,K), higher(M,K,J).
clear_for(P,P) :- position(P,L).
clear_for(P,Q) :- rival(P,Q), position(Q,L), outside(L).
clear_for(P,Q) :- rival(P,Q), down(Q).
contested(P) :- rival(P,Q), position(Q,"tower"), standing(Q).
following(N,M) :- next_round(N,M).
final_round(N) :- last_round(N).
'''
    text += 'uncontested(P) :- ' + ', '.join('clear_for(P,"' + p + '")' for p in PLAYERS) + '.\n\n'
    statuses = ', '.join('send("' + p + '","status",N,P,C,L,H,E)' for p in PLAYERS)
    text += 'observing(N), look(P), body(P,C,L,H,E) -> body(P,C,L,H,E), done(P), send(P,"turn",N,P,C,L,H,E), ' + statuses + '.\n'
    text += f'stage("observe",N), {all_tokens("done")} -> stage("plan",N), {all_tokens("awaiting")}.\n'
    text += 'planning(N), awaiting(P), recv(P,"act",N,A,T) -> intent(P,A,T), done(P).\n'
    text += f'stage("plan",N), {all_tokens("done")} -> stage("act",N).\n\n'

    def action(name, target, klass='C', extra='', newloc='L', newcharge='E', damage_to='P', dmg=0, heal_to='P', heal=0, claim='none', alive=True):
        lhs = f'phase("act"), intent(P,"{name}",{target}), body(P,{klass},L,H,E)'
        if alive:
            lhs += ', healthy(H)'
        if extra:
            lhs += ', ' + extra
        rhs = f'body(P,{klass},{newloc},H,{newcharge}), impact(P,{damage_to},{dmg},{heal_to},{heal}), claim(P,"{claim}"), done(P)'
        return lhs + ' -> ' + rhs + '.\n'

    text += action('wait', '"self"', alive=False)
    text += action('move', 'D', extra='adjacent(L,D)', newloc='D')
    text += action('strike', 'Q', extra='rival(P,Q), position(Q,L), standing(Q)', damage_to='Q', dmg=1)
    text += action('second_wind', '"self"', '"fighter"', 'charge(E,E2)', newcharge='E2', heal=2)
    text += action('rage', 'Q', '"barbarian"', 'charge(E,E2), rival(P,Q), position(Q,L), standing(Q)', newcharge='E2', damage_to='Q', dmg=3)
    text += action('sneak', 'D', '"rogue"', 'charge(E,E2), secret(L,D)', newloc='D', newcharge='E2')
    text += action('shoot', 'Q', '"ranger"', 'charge(E,E2), rival(P,Q), position(Q,K), near(L,K), standing(Q)', newcharge='E2', damage_to='Q', dmg=2)
    text += action('firebolt', 'Q', '"wizard"', 'charge(E,E2), rival(P,Q), position(Q,K), reach(L,K), standing(Q)', newcharge='E2', damage_to='Q', dmg=3)
    text += action('heal', 'Q', '"cleric"', 'charge(E,E2), position(Q,L), standing(Q)', newcharge='E2', heal_to='Q', heal=3)
    text += action('smite', 'Q', '"paladin"', 'charge(E,E2), rival(P,Q), position(Q,L), standing(Q)', newcharge='E2', damage_to='Q', dmg=2, heal=1)
    text += action('dash', 'D', '"monk"', 'charge(E,E2), two_steps(L,D)', newloc='D', newcharge='E2')
    text += action('raise', '"flag"', extra='position(P,"tower")', claim='raise')
    text += f'\nstage("act",N), {all_tokens("done")} -> stage("damage",N).\n'
    text += 'phase("damage"), impact(P,Q,D,U,A), body(Q,C,L,H,E), damage(H,D,J) -> body(Q,C,L,J,E), mend(P,U,A), done(P).\n'
    text += f'stage("damage",N), {all_tokens("done")} -> stage("heal",N).\n'
    text += 'phase("heal"), mend(P,Q,A), body(Q,C,L,H,E), class_cap(C,M), healing(M,H,A,J) -> body(Q,C,L,J,E), done(P).\n'
    text += f'stage("heal",N), {all_tokens("done")} -> stage("flag",N).\n'
    text += '''phase("flag"), claim(P,"none") -> done(P).
phase("flag"), claim(P,"raise"), down(P) -> done(P).
phase("flag"), claim(P,"raise"), standing(P), contested(P) -> done(P).
phase("flag"), claim(P,"raise"), standing(P), position(P,"tower"), uncontested(P), flag() -> winner(P), done(P).
'''
    text += f'stage("flag",N), {all_tokens("done")}, flag(), following(N,M) -> flag(), stage("observe",M), {all_tokens("look")}.\n'
    text += f'stage("flag",N), {all_tokens("done")}, flag(), final_round(N) -> draw(), {end_messages(chr(34)+"draw"+chr(34))}.\n'
    text += f'stage("flag",N), {all_tokens("done")}, winner(W) -> winner(W), {end_messages("W")}.\n'
    return text


def brain_source():
    text = shared() + '''
seen(N,P,L,H) :- recv("world","status",N,P,C,L,H,E).
active(N,P,L) :- seen(N,P,L,H), healthy(H).
'''

    def action(name, target, klass='C', extra='', alive=True):
        lhs = f'recv("world","turn",N,P,{klass},L,H,E)'
        if alive:
            lhs += ', healthy(H)'
        if extra:
            lhs += ', ' + extra
        return lhs + f' -> send("world","act",N,"{name}",{target}).\n'

    text += '\n' + action('wait', '"self"', alive=False)
    text += action('move', 'D', extra='adjacent(L,D)')
    text += action('strike', 'Q', extra='rival(P,Q), active(N,Q,L)')
    text += action('second_wind', '"self"', '"fighter"', 'charge(E,E2)')
    text += action('rage', 'Q', '"barbarian"', 'charge(E,E2), rival(P,Q), active(N,Q,L)')
    text += action('sneak', 'D', '"rogue"', 'charge(E,E2), secret(L,D)')
    text += action('shoot', 'Q', '"ranger"', 'charge(E,E2), rival(P,Q), active(N,Q,K), near(L,K)')
    text += action('firebolt', 'Q', '"wizard"', 'charge(E,E2), rival(P,Q), active(N,Q,K), reach(L,K)')
    text += action('heal', 'Q', '"cleric"', 'charge(E,E2), active(N,Q,L)')
    text += action('smite', 'Q', '"paladin"', 'charge(E,E2), rival(P,Q), active(N,Q,L)')
    text += action('dash', 'D', '"monk"', 'charge(E,E2), two_steps(L,D)')
    text += action('raise', '"flag"', extra='seen(N,P,"tower",H)')
    text += 'recv("world","end",W) -> game_over(W).\n'
    return text


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    (root / 'world.pmr').write_text(world_source(), encoding='utf-8')
    (root / 'brain.pmr').write_text(brain_source(), encoding='utf-8')
