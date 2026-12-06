"""Play or replay The Stone Crossing using the ordinary Game API."""
import argparse
import json
from pathlib import Path
from random import Random
from petrell.presentation.session import add_arguments, configured_session
from .scenario import ACTORS, PLAYERS, ROOT, load_game, world_source, brain_source


class Quit(Exception):
    pass


def order_menus(options):
    result = {}
    for t in options:
        msg = t.rhs[0]
        if msg.name == 'send' and msg.args[:2] == ('world', 'order'):
            _, _, rnd, actor, action, target = msg.args
            result.setdefault(actor, {})[(action, target)] = t
    return result


def battlefield(game):
    state = game.state('world')
    units = {a.args[0]: a.args[1:] for a in state if a.name == 'unit'}
    leaders = {a.args[0]: a.args[1:] for a in state if a.name == 'leader'}
    wagon, = (a.args[0] for a in state if a.name == 'wagon')
    result = next((a.args for a in state if a.name == 'winner'), None)
    return units, leaders, wagon, result


def show(game, write=print):
    units, leaders, wagon, result = battlefield(game)
    write('Wagon: ' + wagon)
    for p in PLAYERS:
        own = {s: v for s, v in units.items() if v[0] == p}
        living = sum(v[3] for v in own.values())
        steady = sum(v[3] for v in own.values() if v[4])
        write(f'{p.upper()} — {living}/30 surviving, {steady} steady; leader at {leaders[p+"_leader"][1]}')
        for s, (_, kind, loc, hp, morale, ammo) in sorted(own.items()):
            status = ' destroyed' if not hp else ' routed' if not morale else ''
            arrows = f' arrows={ammo}' if kind == 'archer' else ''
            write(f'  {s:14} {loc:12} fighters={hp} morale={morale}{arrows}{status}')
    control = sorted(a.args[0] for a in game.derived('world') if a.name == 'secured' and a.args[1] == 'bridge')
    write('Bridge: ' + (control[0] if control else 'uncontrolled/contested'))
    if result:
        write(f'Winner: {result[0]} ({result[1]})')


def read_replay(path):
    rounds = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(rounds, list) or not rounds:
        raise ValueError('replay must contain rounds')
    for orders in rounds:
        if not isinstance(orders, dict) or set(orders) - set(ACTORS):
            raise ValueError('invalid replay actor')
        if any(not isinstance(order, list) or len(order) != 2 or not all(isinstance(v, str) for v in order)
               for order in orders.values()):
            raise ValueError('invalid replay order')
    return rounds


def play(game, *, replay=None, seed=0, read=input, write=print, on_round=None, presentation=None):
    """Select legal named transitions; no rules are implemented here."""
    if presentation is not None:
        presentation.attach(game)
    try:
        return _play(game, replay=replay, seed=seed, read=read, write=write,
                     on_round=on_round, presentation=presentation)
    finally:
        if presentation is not None:
            presentation.detach()


def _play(game, *, replay, seed, read, write, on_round, presentation):
    rng = Random(seed)
    game.world_phase(100, rng.choice)
    if presentation is not None:
        presentation.committed(game, write)
    rnd = 0
    try:
        while any(game.options(p) for p in game.players):
            if battlefield(game)[3] is not None:
                game.round(lambda p, s, opts: opts[0], select_world=rng.choice)
                if presentation is not None:
                    presentation.committed(game, write)
                break
            if replay is not None and rnd >= len(replay):
                raise ValueError('replay ended before victory')
            write(f'\nROUND {rnd+1}')
            if presentation is None or presentation.config.show_symbolic:
                show(game, write)
            orders = replay[rnd] if replay is not None else None
            chosen = {}

            def select(player, state, options):
                menus = order_menus(options)
                actor = min(menus)
                menu = menus[actor]
                frame = None
                if presentation is not None:
                    write(f'{player.upper()} / {actor}')
                    frame = presentation.menu(game, player, state, tuple(menu.values()), write, indent='  ')
                    write('s. show exact symbolic representation')
                if orders is not None:
                    choice = tuple(orders.get(actor, ('wait', 'self')))
                    if choice not in menu:
                        raise ValueError(f'round {rnd+1}: illegal order {actor} {choice}; legal: {tuple(menu)}')
                else:
                    items = list(menu)
                    if presentation is None:
                        write(f'{player.upper()} / {actor}')
                        for i, (action, target) in enumerate(items, 1):
                            write(f'  {i}. {action} {target}')
                    while True:
                        value = read('Order (q quits)> ').strip()
                        if value == 's' and frame is not None:
                            presentation.exact(frame, write)
                            continue
                        if value in ('q', 'quit'):
                            raise Quit
                        try:
                            number = int(value)
                        except ValueError:
                            number = 0
                        if 1 <= number <= len(items):
                            choice = items[number-1]
                            break
                        write('Choose a listed order; wait is an explicit action.')
                chosen[actor] = choice
                if replay is not None:
                    write(f'  {actor}: {choice[0]} {choice[1]}')
                return menu[choice]

            game.round(select, brain_budget=7, select_world=rng.choice)
            if game.options('world'):
                raise RuntimeError('world did not quiesce within its wave budget')
            if set(chosen) != set(ACTORS):
                raise RuntimeError('incomplete command round')
            rnd += 1
            if presentation is not None:
                presentation.committed(game, write)
            if on_round is not None:
                on_round(rnd, game, chosen)
        if replay is not None and rnd != len(replay):
            raise ValueError('unused replay rounds')
    except (Quit, EOFError, KeyboardInterrupt):
        write('Stopped; incomplete command rounds are not committed.')
        return rnd
    write(f'\nAFTER {rnd} ROUNDS')
    if presentation is None or presentation.config.show_symbolic:
        show(game, write)
    else:
        result = battlefield(game)[3]
        if result:
            write(f'Winner: {result[0]} ({result[1]})')
    return rnd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', nargs='?', const='delivery', choices=('delivery', 'capture'))
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--export', type=Path, help='write complete standalone PMR documents to this directory')
    add_arguments(parser)
    args = parser.parse_args()
    if args.export is not None:
        args.export.mkdir(parents=True, exist_ok=True)
        (args.export / 'world.pmr').write_text(world_source(), encoding='utf-8')
        (args.export / 'brain.pmr').write_text(brain_source(), encoding='utf-8')
        return
    replay = read_replay(ROOT / (args.replay + '.json')) if args.replay else None
    with configured_session(args, parser, ROOT) as presentation:
        play(load_game(), replay=replay, seed=args.seed, presentation=presentation)


if __name__ == '__main__':
    main()
