"""Run the shipped Nim rules in direct T, specialized T, or native M."""
import argparse
from functools import cache
import json
from pathlib import Path
from random import Random

from proteus_bootstrap import core as t, machine, relations as r
from proteus_bootstrap.internal import S


BACKENDS = ("direct-t", "specialized-t", "native-m", "native-lambda")
MOVES = ("1", "2")
PROVIDERS = ("z3", "highs", "cp_sat")
RULES = Path(__file__).with_name("game.json")


def tokens(count):
    return t.L(*(["token"] * count))


def configuration(moves):
    return t.L(*(t.L(move, tokens(int(move))) for move in moves))


def rules_program():
    # Input is (configuration, request). Requests are [operation, pile, move].
    def empty(expr):
        return t.E(expr, t.Q(None))

    illegal = t.Q(t.L("illegal"))

    # Remove [units] from [pile], returning a tagged result.
    pile, units = t.at(0), t.at(1)
    remove = t.I(
        empty(units),
        t.I(empty(pile), t.Q(t.L("win")), t.A(t.Q("continue"), pile)),
        t.I(empty(pile), illegal, t.C("remove", t.A(t.T(pile), t.T(units)))),
    )

    # Apply one named move by looking it up in the configured move table.
    pile, table, move = t.at(0), t.at(1), t.at(2)
    entry = t.H(table)
    apply_move = t.I(
        empty(table), illegal,
        t.I(t.E(t.at(0, entry), move),
            t.C("remove", t.A(pile, t.at(1, entry))),
            t.C("apply_move", t.A(pile, t.T(table), move))),
    )

    # Enumerate admitted moves using the same removal computation.
    legal_tail = t.C("legal", t.A(pile, t.T(table)))
    legal = t.I(
        empty(table), t.Q(None),
        t.I(t.E(t.C("remove", t.A(pile, t.at(1, entry))), illegal),
            legal_tail, t.P(t.at(0, entry), legal_tail)),
    )

    config, request = t.H(t.X()), t.T(t.X())
    operation, pile, move = (t.at(i, request) for i in range(3))
    dispatch = t.I(
        t.E(operation, t.Q("legal")),
        t.I(empty(pile), t.Q(None), t.C("legal", t.A(pile, config))),
        t.I(empty(pile), t.Q(t.L("terminal")),
            t.C("apply_move", t.A(pile, config, move))),
    )
    return t.program(dispatch, remove=remove, apply_move=apply_move, legal=legal)


def prepare(moves=MOVES, backends=BACKENDS, *, check_tampering=False):
    config = configuration(moves)
    engines = {}
    if "native-lambda" in backends:
        from nim_lambda import prepare_lambda

        engines["native-lambda"] = prepare_lambda(config)
    if set(backends) != {"native-lambda"}:
        program = rules_program()
    if "direct-t" in backends:
        engines["direct-t"] = lambda request: t.run(program, (config, request)).value
    if "specialized-t" in backends or "native-m" in backends:
        residual = t.run(S, (program, config)).value
    if "specialized-t" in backends:
        engines["specialized-t"] = lambda request: t.run(residual, request).value
    if "native-m" in backends:
        kernel = r.artifact("T", r.KERNEL)
        source = r.artifact("T", residual)
        chain = r.invoke(kernel, "construct", t.L(source, t.L("TM")))
        _, witnesses, target = t.items(chain)
        request = r.requested(source, ("TM",), target)
        language, depth, compiled = r.parts(target)
        if language != "M" or depth is not None or not r.accepts(kernel, request, chain):
            raise ValueError("the TM chain failed verification")
        if check_tampering:
            replacement = r.artifact("M", (t.L(t.L("input")), None))
            altered = t.L(source, witnesses, replacement)
            forged_request = r.requested(source, ("TM",), replacement)
            if (r.accepts(kernel, request, altered)
                    or r.accepts(kernel, forged_request, altered)):
                raise ValueError("the verifier accepted an altered TM target")
        engines["native-m"] = lambda arg: machine.run(compiled, arg).value
    return engines


def legal_moves(engine, pile):
    return tuple(t.items(engine(t.L("legal", tokens(pile), None))))


def other(actor):
    return {"white": "black", "black": "white"}[actor]


def transition(engine, pile, actor, move):
    result = tuple(t.items(engine(t.L("step", tokens(pile), move))))
    match result:
        case ("continue", rest):
            return "continue", len(tuple(t.items(rest))), other(actor), None
        case ("win",):
            return "win", 0, other(actor), actor
        case ("terminal",):
            return "terminal", pile, actor, other(actor)
        case ("illegal",):
            return "illegal", pile, actor, None
        case _:
            raise ValueError(f"unexpected T result {result!r}")


def reference_position(game, state):
    pile_field = next(i for i, field in enumerate(game.spec.fields) if field.name == "pile")
    pile = int(game.spec.decode("Pile", state.values[pile_field][0]))
    actor = game.current_controller(state)
    return pile, actor


def reference_menu(game, state, actor):
    return {dict(command.arguments)["n"]: command for command in game.decisions(state, actor)}


def reference_step(game, state, menu, move):
    pile, actor = reference_position(game, state)
    if game.finished(state):
        return ("terminal", pile, actor, reference_winner(game, state)), state
    if move not in menu:
        return ("illegal", pile, actor, None), state
    after, _ = game.execute(state, menu[move], rng=Random(0))
    next_pile, next_actor = reference_position(game, after)
    winner = reference_winner(game, after)
    return ("win" if game.finished(after) else "continue", next_pile, next_actor, winner), after


def reference_winner(game, state):
    # Evaluate the same declared win predicates used by Petrell's search.
    evaluator = game._evaluator(state)
    winners = [actor for actor, predicate in zip(game.players, game.spec.search[1])
               if evaluator.scalar(predicate)]
    if len(winners) > 1:
        raise ValueError("Petrell declared multiple winners")
    return next(iter(winners), None)


def compare(backend, pile, actor, move, actual, expected):
    if actual != expected:
        raise ValueError(
            f"{backend}: pile={pile}, actor={actor}, move={move}: "
            f"expected {expected!r}, got {actual!r}"
        )


def verify():
    from petrell.categorical.game import Game

    engines = prepare(check_tampering=True)
    spec = json.loads(RULES.read_text())
    for pile in range(13):
        for actor in ("white", "black"):
            spec["fields"]["pile"]["initial"] = [str(pile)]
            spec["fields"]["turn"]["initial"] = [actor]
            game = Game.compile(spec)
            state = game.initial_state()
            menu = reference_menu(game, state, actor)
            for backend, engine in engines.items():
                compare(backend, pile, actor, "legal",
                        tuple(sorted(legal_moves(engine, pile))), tuple(sorted(menu)))
            for move in (*MOVES, "unknown"):
                expected, _ = reference_step(game, state, menu, move)
                for backend, engine in engines.items():
                    compare(backend, pile, actor, move,
                            transition(engine, pile, actor, move), expected)

    one_only = prepare(("1",))
    for backend, engine in one_only.items():
        compare(backend, 2, "white", "legal", legal_moves(engine, 2), ("1",))
        compare(backend, 2, "white", "2", transition(engine, 2, "white", "2"),
                ("illegal", 2, "white", None))

    game = Game.compile(json.loads(RULES.read_text()))
    state = game.initial_state()
    positions = dict.fromkeys(engines, reference_position(game, state))
    for move in ("2", "1", "2", "1", "2", "1", "2", "1"):
        pile, actor = reference_position(game, state)
        expected, state = reference_step(game, state, reference_menu(game, state, actor), move)
        if expected[0] not in ("continue", "win"):
            raise ValueError(f"invalid replay move {move} at pile {pile}")
        for backend, engine in engines.items():
            actual = transition(engine, *positions[backend], move)
            compare(backend, pile, actor, move, actual, expected)
            positions[backend] = actual[1:3]
    if not game.finished(state):
        raise ValueError("the replay did not finish")
    print(f"PASS: 26 positions, all {len(BACKENDS)} backends, eight-turn replay, "
          "alternate configuration, and altered-chain rejection")


def solver_player(engine, provider, registry=None):
    from nim_solver import choose_move
    from petrell.computation.providers import standard_registry

    if registry is None:
        registry = standard_registry()

    @cache
    def successors(pile):
        edges = {}
        for move in legal_moves(engine, pile):
            status, child, _, _ = transition(engine, pile, "white", move)
            if status not in ("continue", "win"):
                raise ValueError(f"Proteus rejected its own move {move} at pile {pile}")
            edges[move] = child
        return edges

    return lambda pile: choose_move(pile, successors, registry, provider)


def verify_solver(provider):
    for configuration in (MOVES, ("1",)):
        winning = [False]
        expected = [None]
        for pile in range(1, 13):
            allowed = [int(move) for move in configuration if int(move) <= pile]
            wins = [move for move in allowed if not winning[pile - move]]
            winning.append(bool(wins))
            expected.append(str(min(wins or allowed)))

        for backend, engine in prepare(configuration).items():
            choose = solver_player(engine, provider)
            for pile, move in enumerate(expected):
                compare(backend, pile, "white", f"solve with {configuration}",
                        choose(pile), move)
    print(f"PASS: {provider} agrees with backward induction in "
          f"{2 * 13 * len(BACKENDS)} cases")


def verify_roots(provider):
    from unittest.mock import patch

    from petrell.computation.providers import standard_registry

    registry = standard_registry()
    for moves in (MOVES, ("1",)):
        engines = prepare(moves, backends=("direct-t", "native-lambda"))
        solve_t = solver_player(engines["direct-t"], provider, registry)
        solve_lambda = solver_player(engines["native-lambda"], provider, registry)

        def compare_roots(pile):
            with patch.object(registry, "compute", wraps=registry.compute) as calls:
                expected = solve_t(pile)
                expected_requests = calls.call_args_list[:]
                calls.reset_mock()
                with patch.object(t, "run", side_effect=AssertionError("T evaluator used")), \
                     patch.object(machine, "run", side_effect=AssertionError("M evaluator used")):
                    actual = solve_lambda(pile)
                compare("native-lambda", pile, "white", "solver request",
                        calls.call_args_list, expected_requests)
            compare("native-lambda", pile, "white", "solver choice", actual, expected)
            return expected

        for pile in range(13):
            compare_roots(pile)

        # Both roots use the same provider throughout a complete solver replay.
        positions = dict.fromkeys(engines, (12, "white"))
        while positions["direct-t"][0]:
            pile, actor = positions["direct-t"]
            move = compare_roots(pile)
            expected = transition(engines["direct-t"], pile, actor, move)
            actual = transition(engines["native-lambda"], *positions["native-lambda"], move)
            compare("native-lambda", pile, actor, move, actual, expected)
            positions["direct-t"] = expected[1:3]
            positions["native-lambda"] = actual[1:3]
    print(f"PASS: T and native Lambda sent identical requests to {provider} "
          "at every pile and completed both replays")


def verify_portability():
    """Cross two independently authored rule modules with two checked solvers."""
    from nim_solver import game_graph
    from proteus_bootstrap.handover import bottom_up, depth_first, solve_checked

    pairings = 0
    for moves in (MOVES, ("1",)):
        expected = [False]
        for pile in range(1, 13):
            expected.append(any(not expected[pile - int(move)]
                                for move in moves if int(move) <= pile))

        for formalism, engine in prepare(moves, backends=("direct-t", "native-lambda")).items():
            def successors(pile):
                return {move: transition(engine, pile, "white", move)[1]
                        for move in legal_moves(engine, pile)}

            for pile, wins in enumerate(expected):
                graph = game_graph(pile, successors)
                ordered = {node: graph[node] for node in sorted(graph)}
                for node, edges in graph.items():
                    reference = {move: node - int(move)
                                 for move in moves if int(move) <= node}
                    compare(formalism, node, "white", "successors", edges, reference)
                for solver in (bottom_up, depth_first):
                    answer = tuple(t.items(solve_checked(ordered, pile, solver)))
                    compare(formalism, pile, "white", solver.__name__,
                            answer[0], "won" if wins else "lost")
                    if wins:
                        compare(formalism, pile, "white", answer[1],
                                expected[ordered[pile][answer[1]]], False)
                    pairings += 1

    tied = {0: {}, 1: {"left": 0, "right": 0}}
    if (solve_checked(tied, 1, bottom_up), solve_checked(tied, 1, depth_first)) != (
        t.L("won", "left"), t.L("won", "right")
    ):
        raise AssertionError("both valid answers to a tied position must pass")

    graph = {0: {}, 1: {"1": 0}}
    if solve_checked(graph, 1, lambda *_: None) != t.L("inconclusive"):
        raise AssertionError("an inconclusive solve was treated as a definitive result")
    try:
        solve_checked(graph, 1, lambda *_: (None, {0: False, 1: False}))
    except ValueError:
        pass
    else:
        raise AssertionError("false claim of no winning move passed evidence checking")
    print(f"PASS: {pairings} formalism/solver cases, exact successor sets, "
          "and separate handling of false claims and inconclusive results")


def play(backend, computer=None, provider="z3"):
    engine = prepare(backends=(backend,))[backend]
    choose = solver_player(engine, provider) if computer else None
    pile, actor = 12, "white"
    while True:
        moves = ", ".join(legal_moves(engine, pile))
        if actor == computer:
            move = choose(pile)
            print(f"{actor}, {pile} tokens. Takes {move} ({provider}).")
        else:
            try:
                move = input(f"{actor}, {pile} tokens. Take {moves}> ").strip()
            except EOFError:
                print()
                return
        status, pile, actor, winner = transition(engine, pile, actor, move)
        if status == "illegal":
            print("Illegal move.")
        if winner is not None:
            print(f"{winner} wins.")
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument("--verify", action="store_true", help="compare all paths with Petrell")
    verification.add_argument("--verify-roots", action="store_true",
                              help="check identical solver requests from T and Lambda")
    verification.add_argument("--verify-portability", action="store_true",
                              help="check the two-formalism/two-solver contract")
    parser.add_argument("--backend", choices=BACKENDS, default="native-m")
    parser.add_argument("--computer", choices=("white", "black"))
    parser.add_argument("--provider", choices=PROVIDERS,
                        help="computer solver (default: z3); with verification, check this provider")
    args = parser.parse_args()
    if args.computer and (args.verify or args.verify_roots or args.verify_portability):
        parser.error("--computer requires interactive play")
    if args.provider and args.verify_portability:
        parser.error("--verify-portability supplies both checked solvers")
    if args.provider and not (args.verify or args.verify_roots or args.computer):
        parser.error("--provider requires verification or --computer")
    try:
        if args.verify_portability:
            verify_portability()
        elif args.verify_roots:
            verify_roots(args.provider or "z3")
        elif args.verify:
            verify()
            if args.provider:
                verify_solver(args.provider)
        else:
            play(args.backend, args.computer, args.provider or "z3")
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
