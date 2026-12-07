"""Gregory Yob's classic Hunt the Wumpus, implemented with Petrell PMR.

Python constructs the initial facts, selects enabled transitions and renders
private observations. All subsequent world changes are made by rewrite rules.
"""
import argparse
from random import Random

from petrell import Game, parse


CAVE = (
    (2, 5, 8), (1, 3, 10), (2, 4, 12), (3, 5, 14), (1, 4, 6),
    (5, 7, 15), (6, 8, 17), (1, 7, 9), (8, 10, 18), (2, 9, 11),
    (10, 12, 19), (3, 11, 13), (12, 14, 20), (4, 13, 15),
    (6, 14, 16), (15, 17, 20), (7, 16, 18), (9, 17, 19),
    (11, 18, 20), (13, 16, 19),
)
ROOMS = tuple(range(1, 21))
PLAYER = 'hunter'

WORLD_RULES = """
hunter(P,L) :- at(P,L).
monster(L) :- wumpus(L).
adjacent(L,D,B) :- near(L,D,B).
edge(L,D) :- near(L,D,1).
wake_to(L,D) :- edge(L,D).
wake_to(L,L) :- room(L).
different(L,D) :- unequal(L,D).
destination(D) :- room(D).
kind(L,K) :- terrain(L,K).
remaining(P,N) :- ammo(P,N).
positive(N) :- decrement(N,M).
view(L,A,B,C,S,H,T) :- exits(L,A,B,C), monster(W),
    pit_pair(I,J), bat_pair(K,M), near(L,W,S),
    near(L,I,U), near(L,J,V), warning_count(U,V,H),
    near(L,K,X), near(L,M,Y), warning_count(X,Y,T).

report(P), hunter(P,L), remaining(P,N), view(L,A,B,C,S,H,T)
    -> turn(P), send(P,"view",L,A,B,C,N,S,H,T).

turn(P), recv(P,"move",D), at(P,L), wake_to(L,D)
    -> at(P,D), arrival(P).

arrival(P), hunter(P,L), monster(L)
    -> wake(P,"bump"), send(P,"event","bump").
arrival(P), hunter(P,L), monster(W), different(L,W)
    -> hazard(P).
hazard(P), hunter(P,L), kind(L,"pit")
    -> result(P,"pit"), send(P,"end","pit").
hazard(P), at(P,L), kind(L,"bat"), destination(D)
    -> at(P,D), arrival(P), send(P,"event","bat").
hazard(P), hunter(P,L), kind(L,"safe")
    -> report(P).

turn(P), recv(P,"shoot",D,A,B,C,E), hunter(P,L),
    ammo(P,N), decrement(N,M)
    -> ammo(P,M), flight(P,L,D,A,B,C,E).

flight(P,L,D,A,B,C,E), edge(L,D)
    -> landed(P,D,A,B,C,E).
flight(P,L,D,A,B,C,E), adjacent(L,D,0), edge(L,R)
    -> landed(P,R,A,B,C,E).
landed(P,L,A,B,C,E), monster(L)
    -> result(P,"won"), send(P,"end","won").
landed(P,L,A,B,C,E), hunter(P,L), monster(W), different(L,W)
    -> result(P,"arrow"), send(P,"end","arrow").
landed(P,L,A,B,C,E), hunter(P,H), monster(W),
    different(L,H), different(L,W)
    -> flight(P,L,A,B,C,E,0).
flight(P,L,0,0,0,0,0)
    -> wake(P,"miss"), send(P,"event","miss").

wake(P,R), wumpus(W), wake_to(W,D)
    -> wumpus(D), check(P,R).
check(P,R), hunter(P,L), monster(L)
    -> result(P,"wumpus"), send(P,"end","wumpus").
check(P,"bump"), hunter(P,L), monster(W), different(L,W)
    -> hazard(P).
check(P,"miss"), hunter(P,L), monster(W), different(L,W),
    remaining(P,0)
    -> result(P,"empty"), send(P,"end","empty").
check(P,"miss"), hunter(P,L), monster(W), different(L,W),
    remaining(P,N), positive(N)
    -> report(P).
"""

VIEW = 'recv("world","view",L,A,B,C,N,S,H,T)'


def world_source(layout):
    """Layout order: hunter, Wumpus, two pits, two bats."""
    layout = tuple(layout)
    if len(layout) != 6 or len(set(layout)) != 6 or any(
            type(r) is not int or r not in ROOMS for r in layout):
        raise ValueError('six distinct room numbers required')
    h, w, p, q, b, c = layout
    facts = [
        f'at("hunter",{h}).', f'wumpus({w}).',
        f'pit_pair({p},{q}).', f'bat_pair({b},{c}).',
        'ammo("hunter",5).', 'report("hunter").',
    ]
    for r, exits in zip(ROOMS, CAVE):
        a, d, e = exits
        terrain = 'pit' if r in (p, q) else 'bat' if r in (b, c) else 'safe'
        facts.extend((f'room({r}).', f'exits({r},{a},{d},{e}).',
                      f'terrain({r},"{terrain}").'))
        for target in ROOMS:
            facts.append(f'near({r},{target},{int(target in exits)}).')
            if target != r:
                facts.append(f'unequal({r},{target}).')
    facts.extend(f'decrement({n},{n-1}).' for n in range(1, 6))
    facts.extend(f'warning_count({a},{b},{a+b}).' for a in (0, 1) for b in (0, 1))
    return '\n'.join(facts) + '\n' + WORLD_RULES


def brain_source():
    """Only public room numbers and the player's observations enter the brain."""
    rules = [f'room({r}).' for r in ROOMS]
    rules.extend(f'unequal({a},{b}).' for a in ROOMS for b in ROOMS if a != b)
    rules.extend((
        'target(D) :- room(D).',
        'different(A,B) :- unequal(A,B).',
        'recv("world","event",E) -> .',
        'recv("world","end",R) -> game_over(R).',
    ))
    rules.extend(f'{VIEW} -> send("world","move",{d}).' for d in 'ABCL')
    rules.append(f'{VIEW} -> draft().')
    for n in range(6):
        args = [f'R{i}' for i in range(n)]
        draft = 'draft(' + ','.join(args) + ')'
        if n < 5:
            guard = f', different({args[-2]},D)' if n >= 2 else ''
            extended = 'draft(' + ','.join(args + ['D']) + ')'
            rules.append(f'{draft}, target(D){guard} -> {extended}.')
        if n:
            path = ','.join(args + ['0'] * (5-n))
            rules.append(f'{draft} -> send("world","shoot",{path}).')
    return '\n'.join(rules) + '\n'


def load_game(seed=None, *, layout=None):
    rng = Random(seed)
    if layout is None:
        layout = rng.sample(ROOMS, 6)
    return Game(parse(world_source(layout)), {PLAYER: parse(brain_source())})


EVENTS = {
    'bump': 'Oops! You bumped into the Wumpus.',
    'bat': 'Super bats! They carry you to another room.',
    'miss': 'Missed!',
}
ENDINGS = {
    'won': 'You got the Wumpus! You win.',
    'pit': 'You fell into a bottomless pit. You lose.',
    'arrow': 'Your own arrow hit you. You lose.',
    'wumpus': 'The Wumpus ate you. You lose.',
    'empty': 'You ran out of arrows. You lose.',
}


def action_map(game):
    """Index inferred brain transitions by their visible action."""
    result = {}
    for option in game.options(PLAYER):
        for atom in option.rhs:
            if atom.name == 'send':
                result[atom.args[1:]] = option
            elif atom.name == 'draft':
                key = ('aim', atom.args[-1]) if atom.args else ('shoot',)
                result[key] = option
    return result


def play(game, *, seed=None, read=input, write=print):
    rng = Random(seed)

    def commit(option):
        game.round(lambda p, state, opts: option, select_world=rng.choice,
                   world_budget=1000)
        if game.options('world'):
            raise RuntimeError('world wave budget exhausted')

    def ask(prompt):
        answer = read(prompt).strip().lower()
        if answer in ('q', 'quit'):
            raise EOFError
        return answer

    def choose_number(prompt, allowed):
        while True:
            try:
                n = int(ask(prompt))
                if n in allowed:
                    return n
            except ValueError:
                pass
            write('Not possible. Try again.')

    game.world_phase(1000, rng.choice)
    if game.options('world'):
        raise RuntimeError('initial world phase did not quiesce')
    write('HUNT THE WUMPUS')
    write('Find the Wumpus, avoid pits and bats, and use your five arrows wisely.')
    write('Enter q at any prompt to quit.')
    try:
        while True:
            # Events and final acknowledgements are brain rewrites, not world
            # decisions. Never inspect hidden world facts to render the game.
            for topic, messages in (('event', EVENTS), ('end', ENDINGS)):
                while True:
                    option = next((t for t in game.options(PLAYER)
                                   if any(a.name == 'recv' and
                                          a.args[:2] == ('world', topic)
                                          for a in t.lhs)), None)
                    if option is None:
                        break
                    atom = next(a for a in option.lhs if a.name == 'recv')
                    value = atom.args[2]
                    write(messages[value])
                    game.step(PLAYER, option)
                    if topic == 'end':
                        return value
            view, = (a.args[2:] for a in game.state(PLAYER)
                     if a.name == 'recv' and a.args[:2] == ('world', 'view'))
            loc, a, b, c, ammo, smell, draft, bats = view
            write('')
            if smell:
                write('I smell a Wumpus!')
            for _ in range(draft):
                write('I feel a draft.')
            for _ in range(bats):
                write('Bats nearby!')
            write(f'You are in room {loc}. Arrows: {ammo}.')
            write(f'Tunnels lead to {a}, {b}, {c}. (You may also stay in {loc}.)')
            actions = action_map(game)
            command = ask('Shoot or move (s/m)? ')
            if command in ('m', 'move'):
                allowed = {key[1] for key in actions if key[0] == 'move'}
                dest = choose_number('Where to? ', allowed)
                commit(actions['move', dest])
            elif command in ('s', 'shoot'):
                count = choose_number('Number of rooms (1-5)? ', range(1, 6))
                commit(actions['shoot',])
                for _ in range(count):
                    actions = action_map(game)
                    allowed = {key[1] for key in actions if key[0] == 'aim'}
                    dest = choose_number('Room #? ', allowed)
                    commit(actions['aim', dest])
                actions = action_map(game)
                fire, = (t for key, t in actions.items() if key[0] == 'shoot')
                commit(fire)
            else:
                write('Choose s or m.')
    except (EOFError, KeyboardInterrupt):
        write('Stopped.')
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, help='reproduce layout and random choices')
    args = parser.parse_args()
    play(load_game(args.seed), seed=args.seed)


if __name__ == '__main__':
    main()
