"""Run or statically verify a data-only categorical game."""
import argparse
import json
from pathlib import Path
from random import Random

from petrell.presentation.config import read_bounded, strict_json
from petrell.presentation.frame import SymbolicPresenter, terminal_text
from petrell.presentation.session import add_arguments, configured_session, PresentationSession
from .schema import SpecificationError, compile_specification
from .presentation import make_frame


def load(path):
    return strict_json(read_bounded(path, 4 * 1024 * 1024))


def print_report(report, write=print):
    for name, result in report.findings.items():
        write(f"{name}: {result.status}" + (f" ({result.reason})" if result.reason else ""))
        if result.witness is not None and result.status == "disproved":
            write("  counterexample: " + json.dumps(result.witness, ensure_ascii=True))
    write(f"states={report.states} transitions={report.transitions}")


def play(game, *, humans, rounds, rng, order="canonical", session=None,
         read=input, write=print, coalesce=False, board=None, adversarial=None):
    state = game.initial_state()
    previous = {}
    presenter = SymbolicPresenter()

    def display(frame):
        if session is None:
            PresentationSession.emit(presenter.render(frame), write)
        else:
            session.display(frame, write)

    if rounds == 0 or game.finished(state):
        return state
    viewers = tuple(a for a in game.players if a in humans) if humans else game.players

    def menus_at(snapshot):
        controller = game.current_controller(snapshot)
        return {agent: game.decisions(snapshot, agent)
                if controller is None or controller == agent else ()
                for agent in game.players}

    def show(agent, menu=(), events=()):
        observation = game.observe(state, agent)
        if board is not None:
            from .board import render_board
            write(render_board(board, observation))
        display(make_frame(observation, menu, previous=previous.get(agent), events=events))
        previous[agent] = observation

    pending = []
    menus = menus_at(state)
    for agent in viewers:
        if agent in humans and menus[agent]:
            show(agent, menus[agent])
    for turn in range(rounds):
        commands = []
        for agent in game.players:
            menu = menus[agent]
            if not menu:
                continue
            if agent not in humans:
                commands.append(adversarial.choose(state, menu)[0] if adversarial is not None
                                else game.autonomous_choice(state, menu, rng=rng))
                continue
            while True:
                answer = read(terminal_text(agent, multiline=False) + "> ").strip()
                if answer.lower() in ("q", "quit"):
                    return state
                if answer in ("", "0"):
                    break
                try:
                    choice = int(answer)
                except ValueError:
                    choice = -1
                if 1 <= choice <= len(menu):
                    commands.append(menu[choice - 1])
                    break
                write("Choose a listed command, 0 to pass, or q to quit.")
        if not commands:
            break
        state, events = game.execute_round(state, commands, rng=rng, order=order)
        done = game.finished(state) or turn + 1 == rounds
        menus = {} if done else menus_at(state)
        # One frame per perspective combines the committed consequence and
        # the next menu. Do not narrate the identical snapshot twice.
        pending.extend(events)
        if not coalesce or done or any(menus.get(a) for a in humans):
            for agent in viewers:
                show(agent, menus.get(agent, ()) if agent in humans else (), tuple(pending))
            pending.clear()
        if done:
            break
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--runthrough", type=Path,
                        help="replay named decisions and assert expected consequences")
    parser.add_argument("--simulate", action="store_true",
                        help="headless scheduled autonomous simulation; JSON metrics")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--explore", action="store_true")
    parser.add_argument("--winning", nargs=2, metavar=("AGENT", "GOAL"),
                        help="perfect-information winning-region analysis")
    parser.add_argument("--max-states", type=int, default=10000)
    parser.add_argument("--max-transitions", type=int, default=100000)
    parser.add_argument("--max-cells", type=int, default=100000)
    parser.add_argument("--human", default="all", help="all, none, or one agent name")
    parser.add_argument("--ai", choices=("default", "native", "openspiel", "mcts"),
                        default="default", help="opt-in adversarial search provider")
    parser.add_argument("--search-model", choices=("native", "callback"), default="native",
                        help="native compiled game or reference callback model")
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--simulations", type=int, default=256)
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--map", action="store_true",
                        help="display declared hex board and perspective-local reports")
    parser.add_argument("--coalesce", action="store_true",
                        help="combine autonomous activations until next human menu")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--order", choices=("canonical", "random"), default="canonical")
    add_arguments(parser)
    args = parser.parse_args()
    if (args.runthrough or args.simulate) and (args.verify or args.explore or args.winning):
        parser.error("execution and analysis modes are mutually exclusive")
    if args.runthrough and args.simulate:
        parser.error("runthrough and simulation are mutually exclusive")
    if args.ai != "default" and (args.runthrough or args.simulate or
                                  args.verify or args.explore or args.winning):
        parser.error("--ai currently supports interactive play only")
    if args.depth < 1 or args.simulations < 2:
        parser.error("invalid search budget")
    if args.rounds < 0:
        parser.error("negative round budget")
    try:
        from .game import Game, InvalidTransition
    except ImportError as exc:
        parser.error("install bindings/cat89 against the pinned libcat89 revision: " + str(exc))
    try:
        raw = load(args.spec)
        board = raw.get("board") if args.map else None
        if args.map and board is None:
            parser.error("--map requires a board declaration")
        game = Game(compile_specification(raw, max_cells=args.max_cells))
        adversarial = None
        if args.ai != "default":
            from .adversarial import Adversarial
            from cat89 import has_openspiel
            if args.ai != "native" and not has_openspiel():
                parser.error("rebuild binding with WITH_OPENSPIEL=1")
            adversarial = Adversarial(game, provider=args.ai, depth=args.depth,
                                      simulations=args.simulations, seed=args.seed,
                                      backend=args.search_model)
        if args.simulate:
            from .simulation import simulate
            _, report = simulate(game, rounds=args.rounds, seed=args.seed)
            print(json.dumps(report, sort_keys=True))
            return 0 if report["finished"] else 2
        if args.verify or args.explore or args.winning:
            reports = []
            for flag, action in ((args.verify, game.verify), (args.explore, game.explore)):
                if flag:
                    report = action(max_states=args.max_states,
                                    max_transitions=args.max_transitions)
                    print_report(report)
                    reports.append(report)
            statuses = {f.status for r in reports for f in r.findings.values()}
            if args.winning:
                result = game.winning_region(*args.winning, max_states=args.max_states,
                                             max_transitions=args.max_transitions)
                print("winning_region:", result.status,
                      "initial_winning=", result.initial_winning,
                      "states=", result.states, "winning=", result.winning,
                      result.reason)
                statuses.add("disproved" if result.status == "invalid" else result.status)
            return 1 if "disproved" in statuses else 2 if "unknown" in statuses else 0
        humans = (set(game.players) if args.human == "all" else set()
                  if args.human == "none" else {args.human})
        if not humans <= set(game.players):
            parser.error("unknown human agent")
        if args.coalesce and (len(humans) != 1 or game.spec.controller is None):
            parser.error("--coalesce requires exactly one human and an explicit controller")
        if args.spectator or args.presentation_mode == "trace":
            parser.error("categorical spectator and trace modes are not implemented")
        with configured_session(args, parser, args.spec.parent) as session:
            if session is not None and (session.config.spectator or session.config.mode == "trace"):
                parser.error("categorical spectator and trace modes are not implemented")
            try:
                if args.runthrough:
                    from .replay import replay, display_step

                    def on_step(step):
                        display_step(step, print)
                        if session is not None:
                            session.display(make_frame(step.after, previous=step.before,
                                                       events=(step.event,)), print)

                    viewer = next(iter(humans)) if len(humans) == 1 else None
                    result = replay(game, load(args.runthrough), on_step=on_step,
                                    viewer=viewer)
                    print("Runthrough passed:", len(result.events), "decisions;",
                          "finished =", game.finished(result.state))
                else:
                    play(game, humans=humans, rounds=args.rounds, rng=Random(args.seed),
                         order=args.order, session=session, coalesce=args.coalesce, board=board,
                         adversarial=adversarial)
            except (EOFError, KeyboardInterrupt):
                return 0
    except (OSError, ValueError, SpecificationError, InvalidTransition) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
