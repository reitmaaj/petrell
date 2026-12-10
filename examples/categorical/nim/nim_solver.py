"""Translate a finite Proteus Nim game graph to Petrell's linear contract."""
from petrell.computation.core import ExecutionStatus, Limits, Request, Value
from petrell.computation.linear import Model, OPERATION, REPRESENTATION


def game_graph(pile, successors):
    graph = {}
    pending = [pile]
    while pending:
        position = pending.pop()
        if position in graph:
            continue
        edges = successors(position)
        if any(not 0 <= child < position for child in edges.values()):
            raise ValueError(f"Nim graph has a nondecreasing move at pile {position}")
        graph[position] = edges
        pending.extend(edges.values())
    return graph


def linear_problem(graph, root):
    winning = {pile: f"win_{pile}" for pile in sorted(graph)}
    variables = [[name, 0, int(bool(graph[pile])), 0] for pile, name in winning.items()]
    constraints, coefficients = [], []

    def row(name, lo, hi, terms):
        constraints.append([name, lo, hi])
        coefficients.extend([name, variable, coefficient] for variable, coefficient in terms)

    for pile, edges in graph.items():
        children = sorted(set(edges.values()))
        if not children:
            continue
        # The position wins iff at least one successor loses.
        for child in children:
            row(f"win_{pile}_from_{child}", 1, 2, [(winning[pile], 1), (winning[child], 1)])
        row(f"win_{pile}_only_if", 0, len(children),
            [(winning[pile], 1), *((winning[child], 1) for child in children)])

    choices = {}
    for rank, (move, child) in enumerate(sorted(graph[root].items(), key=lambda edge: int(edge[0]))):
        choice = f"take_{rank}"
        choices[choice] = move
        variables.append([choice, 0, 1, rank])
        # A winning root must select a losing child. At a losing root all
        # moves remain available, so the objective also handles the fallback.
        row(f"eligible_{rank}", 0, 2,
            [(choice, 1), (winning[root], 1), (winning[child], 1)])
    row("select_move", 1, 1, [(choice, 1) for choice in choices])
    return Value.of({"variables": variables, "constraints": constraints,
                     "coefficients": coefficients}), choices


def choose_move(pile, successors, registry, provider):
    graph = game_graph(pile, successors)
    if not graph[pile]:
        return None
    payload, choices = linear_problem(graph, pile)
    request = Request(f"nim-{pile}", OPERATION, REPRESENTATION, payload,
                      Limits(timeout_ms=5_000))
    response = registry.compute(provider, request)
    if response.status is not ExecutionStatus.COMPLETED or response.outcome != "optimal":
        raise ValueError(f"{provider} solver at pile {pile}: {response.status.value}, "
                         f"{response.outcome or 'no outcome'}, {response.evidence.unpack()}")
    assignment = dict(response.payload.unpack()["assignments"])
    Model.from_value(payload).objective(assignment)
    return next(move for choice, move in choices.items() if assignment[choice])
