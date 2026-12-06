"""The Nine Shores: a rule-driven heroic sandbox."""
from pathlib import Path
from random import Random

from petrell import Game, parse

ROOT = Path(__file__).resolve().parent
PLAYER = 'hero'


def load_game():
    world = parse((ROOT / 'world.pmr').read_text(encoding='utf-8'))
    brain = parse((ROOT / 'brain.pmr').read_text(encoding='utf-8'))
    return Game(world, {PLAYER: brain})


def world_policy(seed=0):
    """Priority by rule order; canonical tie-breaking at seed zero.

    Other seeds randomize same-rule ties.

    The engine decides eligibility and resource conflicts. This policy only
    prefers substantive autonomous actions to the final quiet/pass rules.
    """
    rng = Random(seed)

    def choose(options):
        priority = min(t.rule_index for t in options)
        tied = tuple(t for t in options if t.rule_index == priority)
        return tied[0] if seed == 0 else rng.choice(tied)
    return choose


def action_menu(options):
    result = {}
    for t in options:
        for atom in t.rhs:
            if atom.name == 'send' and atom.args[:2] == ('world', 'act'):
                key = tuple(atom.args[2:])
                if key in result:
                    raise ValueError('duplicate action')
                result[key] = t
    return result


def turn(game, action, select_world):
    """Advance exactly one physical turn with an admitted named action."""
    options = game.options(PLAYER)
    menu = action_menu(options)
    if action not in menu:
        raise ValueError(f'illegal action {action!r}; available: {tuple(menu)}')
    chosen = menu[action]
    game.round(lambda player, state, choices: chosen,
               world_budget=100, select_world=select_world)
    if game.options('world'):
        raise RuntimeError('world did not quiesce')


def rows(game, name):
    return {a.args for a in game.state('world') if a.name == name}
