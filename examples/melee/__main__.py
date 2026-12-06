"""Launch the eight-player hilltop game using Petrell's standard REPL."""
import argparse
from pathlib import Path
from random import Random

from petrell import Game, parse
from petrell.repl import run_repl
from petrell.presentation.session import add_arguments, configured_session


ROOT = Path(__file__).resolve().parent
PLAYERS = ('barbarian', 'cleric', 'fighter', 'monk', 'paladin', 'ranger', 'rogue', 'wizard')


def load_game():
    world = parse((ROOT / 'world.pmr').read_text(encoding='utf-8'))
    brain = parse((ROOT / 'brain.pmr').read_text(encoding='utf-8'))
    return Game(world, dict.fromkeys(PLAYERS, brain))


def main():
    parser = argparse.ArgumentParser(description='Banner of the Hill: eight-player Petrell melee')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--replay', action='store_true', help='replay the recorded numbered choices')
    add_arguments(parser)
    args = parser.parse_args()
    game = load_game()
    print('Banner of the Hill: claim the tower while no living rival occupies it.')
    print('Select the numbered wait action to skip a physical turn.')
    read = input
    if args.replay:
        commands = iter((ROOT / 'runthrough.txt').read_text(encoding='utf-8').splitlines())

        def read(prompt):
            choice = next(commands, None)
            if choice is None:
                raise EOFError('recorded inputs exhausted')
            print(prompt + choice)
            return choice

    with configured_session(args, parser, ROOT) as presentation:
        run_repl(game, read=read, select_world=Random(args.seed).choice, presentation=presentation)
    for atom in game.state('world'):
        if atom.name == 'winner':
            print(f'Winner: {atom.args[0]}')
        elif atom.name == 'draw':
            print('Draw: no flag raised in 16 rounds.')


if __name__ == '__main__':
    main()
