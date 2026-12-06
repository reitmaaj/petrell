"""Play The Nine Shores, an open-ended heroic sandbox."""
import argparse
import json
from pathlib import Path
from .scenario import ROOT, PLAYER, action_menu, load_game, world_policy, rows
from petrell.presentation.session import add_arguments, configured_session
from petrell.repl import run_repl


def replay(game, actions, select_world, presentation=None, write=print, on_turn=None):
    if presentation is not None:
        presentation.attach(game)
    try:
        game.world_phase(100, select_world)
        if game.options('world'):
            raise RuntimeError('initial world did not quiesce')
        if presentation is not None:
            presentation.committed(game, write)
        for i, raw in enumerate(actions, 1):
            action = tuple(raw)
            def choose(player, state, options):
                menu = action_menu(options)
                if action not in menu:
                    raise ValueError(f'turn {i}: illegal action {action}; legal: {tuple(menu)}')
                if presentation is not None:
                    presentation.menu(game, player, state, options, write)
                return menu[action]
            write(f'Turn {i}: {action[0]} {action[1]}')
            game.round(choose, world_budget=100, select_world=select_world)
            if game.options('world'):
                raise RuntimeError('world did not quiesce')
            if presentation is not None:
                presentation.committed(game, write)
            # Replay output is an explicitly omniscient diagnostic, not player
            # information sent to the model.
            write('Hero: ' + str(sorted(rows(game, 'hero'))))
            write('World reports: ' + str(sorted(r for r in rows(game, 'report') if r[1] != 'quiet')))
            if on_turn is not None:
                on_turn(i, game)
        if game.options(PLAYER) and not action_menu(game.options(PLAYER)):
            game.round(lambda p, s, opts: opts[0], select_world=select_world)
            if presentation is not None:
                presentation.committed(game, write)
    finally:
        if presentation is not None:
            presentation.detach()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--rounds', type=int)
    parser.add_argument('--replay', choices=('peacemaker', 'raider', 'wanderer'))
    add_arguments(parser)
    parser.set_defaults(presentation_style='Epic heroic poetry, Eddic alliteration, Kalevala parallelism and Homeric epithets; imaginative metaphor, exact mechanical meaning')
    args = parser.parse_args()
    if args.rounds is not None and args.rounds < 0:
        parser.error('rounds must be nonnegative')
    game = load_game()
    policy = world_policy(args.seed)
    with configured_session(args, parser, ROOT) as presentation:
        if args.replay:
            actions = json.loads((ROOT / (args.replay + '.json')).read_text(encoding='utf-8'))
            replay(game, actions, policy, presentation)
        else:
            run_repl(game, rounds=args.rounds, select_world=policy, presentation=presentation)


if __name__ == '__main__':
    main()
