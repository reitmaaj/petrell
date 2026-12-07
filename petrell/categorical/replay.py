"""Checked, seeded runthroughs using named commands instead of menu indices."""
from dataclasses import dataclass
from random import Random

from petrell.presentation.frame import terminal_text

from .schema import keys, mapping, sequence, require


@dataclass(frozen=True)
class ReplayStep:
    number: int
    before: object
    after: object
    event: object


@dataclass(frozen=True)
class ReplayResult:
    state: object
    events: tuple


def _facts(raw, key):
    values = sequence(raw.get(key, []), key)
    require(all(type(v) is str for v in values), key + " requires fact strings")
    return set(values)


def replay(game, script, *, on_step=None, viewer=None):
    """Trusted regression script; the engine still generates every command.

    Assertions operate on visible observations; optional outcome assertions
    can check the trusted event. Only the visible event reaches rendering.
    """
    keys(script, ("seed", "steps", "finished"))
    require(type(script["seed"]) is int, "runthrough seed must be an integer")
    require(type(script["finished"]) is bool, "finished must be Boolean")
    rng = Random(script["seed"])
    state = game.initial_state()
    events = []
    for number, row in enumerate(sequence(script["steps"], "steps"), 1):
        keys(row, ("actor",),
             ("decision", "arguments", "auto", "outcome", "present", "absent",
              "before_present", "before_absent"))
        actor = row["actor"]
        auto = row.get("auto", False)
        require(type(actor) is str and type(auto) is bool,
                "runthrough requires a named actor and Boolean auto flag")
        require(not auto or "decision" not in row and "arguments" not in row,
                "autonomous replay cannot also prescribe a command")
        if not auto:
            require(type(row.get("decision")) is str and "arguments" in row,
                    "runthrough requires named decision and arguments")
            args = mapping(row["arguments"], "arguments")
        prefix = "step " + str(number) + ": "
        before = game.observe(state, actor)
        shown_before = before if viewer is None else game.observe(state, viewer)
        require(_facts(row, "before_present") <= set(before.facts),
                prefix + "missing required precondition fact")
        require(not (_facts(row, "before_absent") & set(before.facts)),
                prefix + "unexpected precondition fact")
        menu = game.decisions(state, actor)
        if auto:
            require(bool(menu), prefix + "no autonomous decision available")
            command = game.autonomous_choice(state, menu, rng=rng)
        else:
            matches = [d for d in menu if d.name == row["decision"]
                       and len(d.arguments) == len(args)
                       and all(k in args and type(args[k]) is type(v) and args[k] == v
                               for k, v in d.arguments)]
            require(len(matches) == 1, prefix + "decision is not uniquely admissible")
            command = matches[0]
        state, event = game.execute(state, command, rng=rng)
        after = game.observe(state, actor)
        require("outcome" not in row or row["outcome"] == event.outcome,
                prefix + "unexpected execution outcome")
        require(_facts(row, "present") <= set(after.facts),
                prefix + "missing expected observation")
        require(not (_facts(row, "absent") & set(after.facts)),
                prefix + "unexpected observation")
        events.append(event)
        if on_step is not None:
            shown_after = after if viewer is None else game.observe(state, viewer)
            on_step(ReplayStep(number, shown_before, shown_after, event))
    require(game.finished(state) == script["finished"],
            "unexpected terminal status after runthrough")
    return ReplayResult(state, tuple(events))


def display_step(step, write):
    """Compact symbolic trace: only the selected actor's visible changes."""
    actor = step.before.actor
    if actor == step.event.command.actor:
        write(terminal_text(f"{step.number}. {step.event.command.symbolic}",
                            multiline=False))
    else:
        write(f"{step.number}. Observation update")
    for record in step.event.visible_to(actor):
        write("   " + terminal_text(record, multiline=False))
    old, new = set(step.before.facts), set(step.after.facts)
    for fact in sorted(old - new):
        write("   - " + terminal_text(fact, multiline=False))
    for fact in sorted(new - old):
        write("   + " + terminal_text(fact, multiline=False))
