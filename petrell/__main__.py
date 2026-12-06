import argparse
from pathlib import Path
import random
from . import Game, parse, format_state, format_document


def main():
    parser = argparse.ArgumentParser(description='Petrell hot-seat PMR demo')
    parser.add_argument('--world', type=Path, default=Path('examples/world.pmr'))
    parser.add_argument('--brain', type=Path, default=Path('examples/brain.pmr'))
    parser.add_argument('--players', nargs='+', default=['alice', 'bob'])
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--format', type=Path, help='pretty-print a PMR document and exit')
    args = parser.parse_args()
    if args.format:
        print(format_document(parse(args.format.read_text(encoding='utf-8'))), end='')
        return
    if len(set(args.players)) != len(args.players) or args.rounds < 0:
        parser.error('players must be unique and rounds nonnegative')
    brain = parse(args.brain.read_text(encoding='utf-8'))
    game = Game(parse(args.world.read_text(encoding='utf-8')), {p: brain for p in args.players})
    rng = random.Random(args.seed)

    def select(p, state, options):
        print(f'\n{p}:\n{format_state(state)}', end='')
        for i, t in enumerate(options, 1):
            print(f'{i}. {t}')
        while True:
            try:
                choice = input('Choice (0 = pass): ')
            except EOFError:
                return None
            if choice.isascii() and choice.isdecimal() and len(choice) < 10:
                n = int(choice)
                if 0 <= n <= len(options):
                    return options[n - 1] if n else None
            print('Invalid choice.')

    game.world_phase(100, rng.choice)
    for _ in range(args.rounds):
        if not any(game.options(p) for p in game.players) and not game.options('world'):
            break
        game.round(select, select_world=rng.choice)
    for p in game.players:
        print(f'\n{p} final:\n{format_state(game.state(p))}', end='')


if __name__ == '__main__':
    main()
