import argparse
from pathlib import Path
import random
from . import Game, parse, format_document
from .repl import run_repl
from .presentation.session import add_arguments, configured_session


def main():
    parser = argparse.ArgumentParser(description='Petrell hot-seat PMR REPL')
    parser.add_argument('--world', type=Path, default=Path('examples/world.pmr'))
    parser.add_argument('--brain', type=Path, default=Path('examples/brain.pmr'))
    parser.add_argument('--players', nargs='+', default=['alice', 'bob'])
    parser.add_argument('--rounds', type=int, help='maximum rounds (default: unlimited)')
    parser.add_argument('--world-budget', type=int, default=100, help='maximum world waves per phase')
    parser.add_argument('--brain-budget', type=int, default=1, help='maximum private rewrites per turn')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--format', type=Path, help='pretty-print a PMR document and exit')
    add_arguments(parser)
    args = parser.parse_args()
    if args.format:
        print(format_document(parse(args.format.read_text(encoding='utf-8'))), end='')
        return
    if len(set(args.players)) != len(args.players) or 'world' in args.players or not all(args.players):
        parser.error('players must be unique, nonempty and not named world')
    if (args.rounds is not None and args.rounds < 0) or args.world_budget <= 0 or args.brain_budget <= 0:
        parser.error('rounds must be nonnegative and budgets positive')
    brain = parse(args.brain.read_text(encoding='utf-8'))
    game = Game(parse(args.world.read_text(encoding='utf-8')), {p: brain for p in args.players})
    with configured_session(args, parser, args.world.parent) as presentation:
        run_repl(game, rounds=args.rounds, world_budget=args.world_budget,
                 select_world=random.Random(args.seed).choice, brain_budget=args.brain_budget,
                 presentation=presentation)


if __name__ == '__main__':
    main()
