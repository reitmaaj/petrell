"""Author a finite declarative chess benchmark.

This module emits static geometry, finite tables and expressions. It is
not imported by Petrell's game loop or the native search providers.
No move generator or chess engine runs after the specification is built.
"""
import argparse
from itertools import product
import json
from pathlib import Path

FILES = "abcdefgh"
SQUARES = tuple(f + str(r) for r in range(1, 9) for f in FILES)
PLAYERS = ("white", "black")
KINDS = ("pawn", "knight", "bishop", "rook", "queen", "king")
PIECES = ("empty",) + tuple(a + "_" + k for a in PLAYERS for k in KINDS)
FLANKS = ("king_side", "queen_side")
PROMOTIONS = ("queen", "rook", "bishop", "knight")
COUNTERS = tuple(str(i) for i in range(151))


def xy(s):
    return FILES.index(s[0]), int(s[1]) - 1


def square(x, y):
    return FILES[x] + str(y + 1)


def diff(f, t):
    x, y = xy(f)
    u, v = xy(t)
    return u - x, v - y


def orthogonal(f, t):
    x, y = diff(f, t)
    return (x == 0) != (y == 0)


def diagonal(f, t):
    x, y = diff(f, t)
    return abs(x) == abs(y) and x != 0


def knight(f, t):
    x, y = diff(f, t)
    return sorted((abs(x), abs(y))) == [1, 2]


def adjacent(f, t):
    x, y = diff(f, t)
    return max(abs(x), abs(y)) == 1


def ray(f, t):
    if not (orthogonal(f, t) or diagonal(f, t)):
        return ()
    x, y = xy(f)
    dx, dy = diff(f, t)
    sx = (dx > 0) - (dx < 0)
    sy = (dy > 0) - (dy < 0)
    return tuple(square(x + i * sx, y + i * sy)
                 for i in range(1, max(abs(dx), abs(dy))))


def direction(a):
    return 1 if a == "white" else -1


def home_rank(a):
    return "1" if a == "white" else "8"


def C(t, v):
    return ["const", t, v]


def V(x):
    return ["var", x]


def G(f, *a):
    return ["get", f, *a]


def E(a, b):
    return ["eq", a, b]


def N(a):
    return ["not", a]


def A(*a):
    return ["and", *a]


def O(*a):
    return ["or", *a]


def I(c, y, n):
    return ["if", c, y, n]


def Q(op, v, t, body):
    return [op, v, t, body]


def pred(name, *args):
    return ["pred", name, *args]


def write(field, at, value):
    return {"field": field, "at": at, "value": value}


def empty(s):
    return E(G("board", s), C("Occupant", "empty"))


def piece(a, k, s):
    return E(G("board", s), G("piece_id", a, C("Kind", k)))


def clear(f, t):
    i = V("ray_index")
    return Q("forall", "ray_index", "RayIndex",
             O(N(G("ray_present", f, t, i)),
               empty(G("ray_square", f, t, i))))


def attack(a, t):
    f = V("attacker")
    return Q("exists", "attacker", "Square", O(
        A(piece(a, "pawn", f), G("pawn_diagonal", a, f, t)),
        A(piece(a, "knight", f), G("knight_geometry", f, t)),
        A(piece(a, "king", f), G("adjacent", f, t)),
        A(O(piece(a, "bishop", f), piece(a, "queen", f)),
          G("diagonal", f, t), clear(f, t)),
        A(O(piece(a, "rook", f), piece(a, "queen", f)),
          G("orthogonal", f, t), clear(f, t))))


def pawn_move(a, f, t):
    return O(A(empty(t), O(G("pawn_forward", a, f, t),
                             A(G("pawn_double", a, f, t), clear(f, t)))),
             A(N(empty(t)), G("pawn_diagonal", a, f, t)))


def destination(a, t):
    return A(N(G("friendly", a, G("board", t))),
             N(piece(G("other", a), "king", t)))


def rights_updates(f, t):
    out = []
    for side, flank in product(PLAYERS, FLANKS):
        a, k = C("Agent", side), C("Flank", flank)
        rook = G("rook_home", a, k)
        king = G("king_home", a)
        out.append(write("rights", [a, k], A(G("rights", a, k),
                           N(O(E(f, king), E(f, rook), E(t, rook))))))
    return out


def quiet_counter(reset):
    return write("halfmove", [], I(reset, C("Counter", "0"),
                                    G("increment", G("halfmove"))))


def ep_updates(active, target):
    return [write("ep_active", [], active), write("ep_square", [], target)]


def ordinary_updates(a, f, t, promoted=None):
    reset = O(piece(a, "pawn", f), N(empty(t)))
    double = A(piece(a, "pawn", f), G("pawn_double", a, f, t))
    return [
        write("board", [f], C("Occupant", "empty")),
        write("board", [t], G("board", f) if promoted is None else promoted),
        write("king_square", [a], I(piece(a, "king", f), t, G("king_square", a))),
        write("turn", [], G("other", a)),
        quiet_counter(reset),
        *ep_updates(double, I(double, G("ray_square", f, t, C("RayIndex", "0")),
                              C("Square", "a1"))),
        *rights_updates(f, t)
    ]


def rule(params, guard, effects, *, ensure=True):
    result = {"params": {"a": "Agent", **params}, "by": "a",
              "requires": guard, "outcomes": {"moved": {
                  "effects": effects, "reveal": "public"}}}
    if ensure:
        result["ensures"] = N(pred("checked", V("a")))
    return result


def build():
    moves = tuple(f + t for f, t in product(SQUARES, repeat=2)
                  if orthogonal(f, t) or diagonal(f, t) or knight(f, t))
    promotions = tuple(f + t for f, t in product(SQUARES, repeat=2)
                       if (xy(f)[1], xy(t)[1]) in ((6, 7), (1, 0))
                       and abs(diff(f, t)[0]) <= 1)
    ep_moves = tuple(f + t for f, t in product(SQUARES, repeat=2)
                     if (xy(f)[1], xy(t)[1]) in ((4, 5), (3, 2))
                     and abs(diff(f, t)[0]) == 1)
    types = {"Agent": PLAYERS, "Square": SQUARES, "Occupant": PIECES,
             "Kind": KINDS, "Move": moves, "PromotionMove": promotions,
             "EpMove": ep_moves, "Promotion": PROMOTIONS, "Flank": FLANKS,
             "RayIndex": tuple(str(i) for i in range(6)), "Counter": COUNTERS,
             "Bool": (False, True)}
    fields = {}

    def table(name, args, returns, fn):
        values = [fn(*row) for row in product(*(types[t] for t in args))]
        fields[name] = {"args": args, "returns": returns, "initial": values,
                        "visibility": "public", "mutable": False, "observe": False}

    def state(name, args, returns, initial):
        fields[name] = {"args": args, "returns": returns, "initial": initial,
                        "visibility": "public"}

    rank = ("rook", "knight", "bishop", "queen", "king", "bishop", "knight", "rook")
    initial = [("white_" + rank[i]) if j == 0 else "white_pawn" if j == 1
               else ("black_" + rank[i]) if j == 7 else "black_pawn" if j == 6
               else "empty" for j in range(8) for i in range(8)]
    state("board", ["Square"], "Occupant", initial)
    state("turn", [], "Agent", ["white"])
    state("king_square", ["Agent"], "Square", ["e1", "e8"])
    state("rights", ["Agent", "Flank"], "Bool", [True] * 4)
    state("ep_active", [], "Bool", [False])
    state("ep_square", [], "Square", ["a1"])
    state("halfmove", [], "Counter", ["0"])
    state("draw_claimed", [], "Bool", [False])
    table("other", ["Agent"], "Agent", lambda a: PLAYERS[1 - PLAYERS.index(a)])
    table("piece_id", ["Agent", "Kind"], "Occupant", lambda a, k: a + "_" + k)
    table("friendly", ["Agent", "Occupant"], "Bool", lambda a, p: p.startswith(a + "_"))
    table("promotion_id", ["Agent", "Promotion"], "Occupant", lambda a, p: a + "_" + p)
    for name, fn in (("orthogonal", orthogonal), ("diagonal", diagonal),
                     ("knight_geometry", knight), ("adjacent", adjacent)):
        table(name, ["Square", "Square"], "Bool", fn)
    table("ray_present", ["Square", "Square", "RayIndex"], "Bool",
          lambda f, t, i: int(i) < len(ray(f, t)))
    table("ray_square", ["Square", "Square", "RayIndex"], "Square",
          lambda f, t, i: ray(f, t)[int(i)] if int(i) < len(ray(f, t)) else "a1")
    table("pawn_forward", ["Agent", "Square", "Square"], "Bool",
          lambda a, f, t: diff(f, t) == (0, direction(a)))
    table("pawn_double", ["Agent", "Square", "Square"], "Bool",
          lambda a, f, t: xy(f)[1] == (1 if a == "white" else 6)
          and diff(f, t) == (0, 2 * direction(a)))
    table("pawn_diagonal", ["Agent", "Square", "Square"], "Bool",
          lambda a, f, t: abs(diff(f, t)[0]) == 1 and diff(f, t)[1] == direction(a))
    table("promotion_rank", ["Agent", "Square"], "Bool",
          lambda a, t: xy(t)[1] == (7 if a == "white" else 0))
    table("ep_rank", ["Agent", "Square"], "Bool",
          lambda a, f: xy(f)[1] == (4 if a == "white" else 3))
    for prefix, domain in (("move", "Move"), ("promotion", "PromotionMove"), ("ep", "EpMove")):
        table(prefix + "_from", [domain], "Square", lambda m: m[:2])
        table(prefix + "_to", [domain], "Square", lambda m: m[2:])
    table("ep_capture", ["EpMove"], "Square", lambda m: m[2] + m[1])
    table("king_home", ["Agent"], "Square", lambda a: "e" + home_rank(a))
    table("rook_home", ["Agent", "Flank"], "Square",
          lambda a, k: ("h" if k == "king_side" else "a") + home_rank(a))
    table("king_destination", ["Agent", "Flank"], "Square",
          lambda a, k: ("g" if k == "king_side" else "c") + home_rank(a))
    table("rook_destination", ["Agent", "Flank"], "Square",
          lambda a, k: ("f" if k == "king_side" else "d") + home_rank(a))
    table("increment", ["Counter"], "Counter", lambda c: str(min(150, int(c) + 1)))
    table("claimable", ["Counter"], "Bool", lambda c: int(c) >= 100)

    a, m = V("a"), V("m")
    f, t = G("move_from", m), G("move_to", m)
    normal = A(destination(a, t), O(
        A(piece(a, "pawn", f), N(G("promotion_rank", a, t)), pawn_move(a, f, t)),
        A(piece(a, "knight", f), G("knight_geometry", f, t)),
        A(piece(a, "king", f), G("adjacent", f, t)),
        A(O(piece(a, "bishop", f), piece(a, "queen", f)), G("diagonal", f, t), clear(f, t)),
        A(O(piece(a, "rook", f), piece(a, "queen", f)), G("orthogonal", f, t), clear(f, t))))
    decisions = {"move": rule({"m": "Move"}, normal, ordinary_updates(a, f, t))}
    f, t = G("promotion_from", m), G("promotion_to", m)
    guard = A(piece(a, "pawn", f), G("promotion_rank", a, t),
              destination(a, t), pawn_move(a, f, t))
    decisions["promote"] = rule({"m": "PromotionMove", "p": "Promotion"},
                                guard, ordinary_updates(a, f, t, G("promotion_id", a, V("p"))))
    f, t, capture = G("ep_from", m), G("ep_to", m), G("ep_capture", m)
    guard = A(piece(a, "pawn", f), G("ep_rank", a, f), G("pawn_diagonal", a, f, t),
              G("ep_active"), E(G("ep_square"), t), empty(t),
              piece(G("other", a), "pawn", capture))
    decisions["en_passant"] = rule({"m": "EpMove"}, guard, [
        write("board", [f], C("Occupant", "empty")),
        write("board", [t], G("board", f)),
        write("board", [capture], C("Occupant", "empty")),
        write("turn", [], G("other", a)), write("halfmove", [], C("Counter", "0")),
        *ep_updates(C("Bool", False), C("Square", "a1"))])
    k = V("k")
    f, t = G("king_home", a), G("king_destination", a, k)
    rf, rt = G("rook_home", a, k), G("rook_destination", a, k)
    guard = A(G("rights", a, k), piece(a, "king", f), piece(a, "rook", rf),
              clear(f, rf), N(pred("checked", a)), N(attack(G("other", a), rt)))
    decisions["castle"] = rule({"k": "Flank"}, guard, [
        write("board", [f], C("Occupant", "empty")),
        write("board", [rf], C("Occupant", "empty")),
        write("board", [t], G("board", f)), write("board", [rt], G("board", rf)),
        write("king_square", [a], t), write("turn", [], G("other", a)),
        quiet_counter(C("Bool", False)),
        *ep_updates(C("Bool", False), C("Square", "a1")), *rights_updates(f, t)])
    decisions["claim_draw"] = rule({}, G("claimable", G("halfmove")),
                                    [write("draw_claimed", [], C("Bool", True))],
                                    ensure=False)
    s = V("s")
    bare_kings = Q("forall", "s", "Square", O(empty(s),
                         piece(C("Agent", "white"), "king", s),
                         piece(C("Agent", "black"), "king", s)))
    # Bare kings are an exact (but incomplete) dead-position subset.
    explicit_draw = O(G("draw_claimed"), E(G("halfmove"), C("Counter", "150")), bare_kings)
    wins = {side: A(N(explicit_draw), E(G("turn"), C("Agent", PLAYERS[1 - i])),
                    pred("checked", C("Agent", PLAYERS[1 - i])))
            for i, side in enumerate(PLAYERS)}
    weights = {"pawn": 100, "knight": 320, "bishop": 330, "rook": 500, "queen": 900}
    evaluation = []
    for side, k, s in product(PLAYERS, weights, SQUARES):
        x, y = xy(s)
        sign = 1 if side == "white" else -1
        bonus = (y if side == "white" else 7 - y) * 4 if k == "pawn" else 0
        if k in ("knight", "bishop"):
            bonus += 4 * (7 - abs(2*x - 7) - abs(2*y - 7))
        evaluation.append({"when": piece(C("Agent", side), k, C("Square", s)),
                           "weight": sign * (weights[k] + bonus)})
    evaluation.extend({"when": pred("checked", C("Agent", side)),
                       "weight": -25 if side == "white" else 25} for side in PLAYERS)
    del types["Bool"]
    return json.loads(json.dumps({"types": types, "fields": fields,
            "predicates": {"checked": {"params": {"a": "Agent"},
                                       "body": attack(G("other", a), G("king_square", a))}},
            "invariants": {"kings_present": Q("forall", "a", "Agent",
                           piece(V("a"), "king", G("king_square", V("a"))))},
            "controller": G("turn"), "terminal": explicit_draw,
            "decisions": decisions,
            "search": {"max_length": 20000, "terminal_no_actions": True,
                       "wins": wins, "evaluation": evaluation}}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/chess/game.json"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build(), separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
