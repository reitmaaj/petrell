"""Play one character or let all three select autonomously."""
import argparse
from collections import Counter

from petrell import Atom
from petrell.presentation.frame import make_frame
from petrell.presentation.session import add_arguments, configured_session
from .profiles import ACTORS, ROOT
from .policy import autonomous, compulsory, decision_key, reasons, score
from .scenario import load_game, round_once, seeded_world, public_actions
from .saga import Saga

PRIVATE = frozenset(("identity", "trait", "value", "need", "emotion", "bond",
                     "credence", "memory", "goal", "commitment", "last_event",
                     "body", "choice", "thought", "scene", "focus"))
VIEWS = frozenset(("belief", "desire", "support", "oppose", "legal", "plan", "estate_view", "ruler", "purpose_status", "proposal", "pursuit"))


def public_state(game):
    """Only committed deeds, never the world body state or private brains."""
    return Counter(Atom("last", row) for row in public_actions(game))


def decision_record(game, name, state, transition, index):
    """Trace a chosen option using only its pre-choice local snapshot."""
    action, target = decision_key(transition)
    view = game.network.derived_at(name, state)
    bucket = reasons(view)[action, target]
    rows = [Atom("decision", (name, index, action, target))]
    rows.extend(Atom("reason", (name, index, kind, reason, intensity))
                for (kind, reason), intensity in sorted(bucket.items()) if intensity)
    if index == 1:
        rows.extend(Atom("feeling", (name, *a.args))
                    for a in state if a.name == "emotion" and a.args[-1] >= 2)
        rows.extend(Atom("intention", (name, *a.args))
                    for a in state if a.name == "commitment" and a.args[-1] > 0)
    rows.extend(Atom("plan_view", (name, index, *a.args))
                for a in view if a.name == "plan")
    rows.extend(Atom("purpose_view", (name, index, *a.args))
                for a in view if a.name == "purpose_status")
    rows.extend(Atom("purpose_step", (name, index, g, p, rank))
                for a in view if a.name == "pursuit"
                for g, p, act, target, rank in (a.args,)
                if (act, target) == (action, decision_key(transition)[1]))
    # A chosen internal rewrite supplies exact before/after mental changes.
    mutable = {"emotion", "credence", "goal", "commitment"}
    before = {(a.name, *a.args[:-1]): a.args[-1]
              for a in transition.lhs if a.name in mutable}
    after = {(a.name, *a.args[:-1]): a.args[-1]
             for a in transition.rhs if a.name in mutable}
    rows.extend(Atom("mental_change", (name, index, *key, before[key], after[key]))
                for key in sorted(before.keys() & after.keys())
                if before[key] != after[key])
    return rows


def display_turn(game, session, turn, previous, write=print, *, minds=(), trace=()):
    """Narrate every completed turn, even when no human selects actions."""
    current = public_state(game)
    write(f"\nTurn {turn}")
    if session is not None:
        saga = Saga(1, minds)
        saga.append(turn, public_actions(game), trace)
        session.display(saga.frame(game.network.epoch), write)
    else:
        if minds:
            for atom in trace:
                if atom.name == "decision":
                    p, i, a, t = atom.args
                    write(f"  {p} decides {a} {t}")
                elif atom.name == "reason":
                    p, i, k, r, v = atom.args
                    write(f"    {k} {r}: {v}")
                else:
                    write("    " + str(atom.args))
        for p, action, target, result in public_actions(game):
            write(f"{p}: {action} {target} — {result}")
    return current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--human", choices=(*ACTORS, "none"), default="hero")
    parser.add_argument("--turns", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--minds", choices=(*ACTORS, "all", "none"),
                        help="autonomous narrative viewpoint (LLM default: all; none: public only)")
    parser.add_argument("--scene-turns", type=int, default=5,
                        help="turns per autonomous LLM scene, 1–10 (default 5)")
    add_arguments(parser)
    args = parser.parse_args()
    if args.turns < 0:
        parser.error("negative turn count")
    if not 1 <= args.scene_turns <= 10:
        parser.error("--scene-turns must be between 1 and 10")
    if args.minds not in (None, "none") and args.human != "none":
        parser.error("--minds requires --human none")
    if args.spectator:
        parser.error("psyche does not expose NPC private state")
    game = load_game()
    npc = autonomous(game, args.seed)
    world = seeded_world(args.seed)

    with configured_session(args, parser, ROOT) as session:
        trace = []
        counts = Counter()
        viewpoint = args.minds or ("all" if session is not None and args.human == "none" else "none")
        minds = ACTORS if viewpoint == "all" else () if viewpoint == "none" else (viewpoint,)
        saga = Saga(args.scene_turns if args.human == "none" else 1, minds)

        def select(name, state, options):
            forced = compulsory(options)
            if forced is not None:
                return forced
            if name != args.human:
                chosen = npc(name, state, options)
                if name in minds:
                    counts[name] += 1
                    trace.extend(decision_record(game, name, state, chosen, counts[name]))
                return chosen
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
                trace.clear()
                counts.clear()
                round_once(game, select, world)
                if session is None:
                    previous = display_turn(game, None, n + 1, previous,
                                            minds=minds, trace=trace)
                elif saga.append(n + 1, public_actions(game), trace):
                    saga.display(session, game.network.epoch)
            if session is not None:
                saga.display(session, game.network.epoch)
        except (KeyboardInterrupt, EOFError):
            return


if __name__ == "__main__":
    main()
