"""Adapt only explicitly visible categorical data to the existing renderer."""
from collections import Counter

from petrell.presentation.frame import Fact, Frame, Option


def command_option(number, command):
    # No guards, effects, weights, or execution witnesses enter the menu.
    return Option(number, 0, (), (), (), command.symbolic, command.symbolic)


def facts(values):
    return tuple(Fact(atom, str(count)) for atom, count in sorted(values.items())
                 if count > 0)


def make_frame(observation, commands=(), *, previous=None, events=()):
    if previous is not None and previous.actor != observation.actor:
        raise ValueError("cannot combine different observations")
    commands = tuple(commands)
    if any(c.actor != observation.actor for c in commands):
        raise ValueError("cannot present another agent's commands")
    state = Counter(observation.facts)
    old = Counter(() if previous is None else previous.facts)
    visible = []
    number = 1
    for event in events:
        records = event.visible_to(observation.actor, event_id=f"e{number}")
        if records:
            visible.extend(records)
            number += 1
    options = tuple(command_option(i, c) for i, c in enumerate(commands, 1))
    return Frame(component=observation.actor, epoch=observation.revision,
                 kind="categorical_decision" if options else "categorical_event", state=facts(state),
                 added=facts(state - old), removed=facts(old - state),
                 derived=tuple(visible), options=options)
