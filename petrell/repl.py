"""Round-robin, numbered hot-seat menus for communicating PMR brains."""


class _Quit(Exception):
    pass


def run_repl(game, *, read=input, write=print, rounds=None, world_budget=100,
             select_world=lambda options: options[0], brain_budget=1):
    """Run until quiescence, quit, EOF, a round limit or world budget exhaustion."""
    if (rounds is not None and rounds < 0) or world_budget <= 0 or brain_budget <= 0:
        raise ValueError('invalid round or world budget')

    def select(player, state, options):
        write(f'\n{player}:')
        for number, transition in enumerate(options, 1):
            write(f'{number}. {transition}')
        write("0. pass (q to quit)")
        while True:
            choice = read(f'{player}> ').strip()
            if choice in ('q', 'quit', ':quit'):
                raise _Quit
            if choice.isascii() and choice.isdecimal():
                try:
                    number = int(choice)
                except ValueError:
                    number = -1
                if 0 <= number <= len(options):
                    return options[number - 1] if number else None
            write(f'Enter 1-{len(options)}, 0 to pass, or q to quit.')

    def exhausted(steps):
        if steps == world_budget and game.options('world'):
            write('World transition budget exhausted; stopping.')
            return True
        return False

    try:
        if exhausted(game.world_phase(world_budget, select_world)):
            return
        completed = 0
        while rounds is None or completed < rounds:
            if not any(game.options(p) for p in game.players):
                write('No available actions.')
                return
            if exhausted(game.round(select, world_budget, select_world, brain_budget=brain_budget)):
                return
            completed += 1
    except (_Quit, EOFError, KeyboardInterrupt):
        return
