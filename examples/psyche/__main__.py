"""Play one character or let all three select autonomously."""
import argparse
from collections import Counter

from petrell import Atom
from petrell.presentation.frame import make_frame
from petrell.presentation.session import add_arguments, configured_session
from .profiles import ACTORS, ROOT
from .policy import autonomous, compulsory, decision_key, reasons, score
from .scenario import load_game, round_once, seeded_world, public_actions

PRIVATE = frozenset(("identity", "trait", "value", "need", "emotion", "bond",
                     "credence", "memory", "goal", "commitment", "last_event",
                     "body", "choice", "thought"))
VIEWS = frozenset(("belief", "desire", "support", "oppose", "legal"))


def public_state(game):
    """Only committed deeds, never the world body state or private brains."""
    return Counter(Atom("last", row) for row in public_actions(game))


def display_turn(game, session, turn, previous, write=print):
    """Narrate every completed turn, even when no human selects actions."""
    current = public_state(game)
    write(f"\nTurn {turn}")
    if session is not None:
        frame = make_frame("hall", game.network.epoch, "round",
                           current, previous=previous)
        session.display(frame, write)
    else:
        for p, action, target, result in public_actions(game):
            write(f"{p}: {action} {target} — {result}")
    return current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--human", choices=(*ACTORS, "none"), default="hero")
    parser.add_argument("--turns", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    add_arguments(parser)
    args = parser.parse_args()
    if args.turns < 0:
        parser.error("negative turn count")
    if args.spectator:
        parser.error("psyche does not expose NPC private state")
    game = load_game()
    npc = autonomous(game, args.seed)
    world = seeded_world(args.seed)

    with configured_session(args, parser, ROOT) as session:
        def select(name, state, options):
            forced = compulsory(options)
            if forced is not None:
                return forced
            if name != args.human:
                return npc(name, state, options)
            view = game.network.derived_at(name, state)
            why = reasons(view)
            if session:
                local = Counter({a: n for a, n in state.items() if a.name in PRIVATE})
                frame = make_frame(name, game.network.epoch, "decision", local,
                                   (a for a in view if a.name in VIEWS), options)
                session.display(frame, print)
            else:
                print("\n" + name + " — choose a thought or deed")
                for i, t in enumerate(options, 1):
                    action, target = decision_key(t)
                    bucket = why[action, target]
                    labels = ", ".join(("+" if k == "support" else "-") + r
                                       + ":" + str(v) for (k, r), v in sorted(bucket.items()) if v)
                    print(f"{i}. {action} {target} ({labels or 'no stated motive'}; {score(bucket)})")
            while True:
                answer = input("Choice (q quits): ").strip()
                if answer == "q":
                    raise KeyboardInterrupt
                try:
                    i = int(answer)
                    if 1 <= i <= len(options):
                        return options[i - 1]
                except ValueError:
                    pass
                print("Select a listed number.")

        previous = public_state(game)
        try:
            for n in range(args.turns):
                round_once(game, select, world)
                previous = display_turn(game, session, n + 1, previous)
        except (KeyboardInterrupt, EOFError):
            return


if __name__ == "__main__":
    main()
