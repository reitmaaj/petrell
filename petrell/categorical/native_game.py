"""Lower an acyclic, grounded subset of the existing finite game language.

Compilation does not execute game mechanics. It resolves nominal types,
finite quantifiers, static grounded write targets and acyclic predicate
calls into the existing libcat89 expression DAG format.
"""
from itertools import product
from math import prod

from cat89 import GameProgram
from .schema import Expr


class UnsupportedNativeGame(ValueError):
    pass


class Compiler:
    OPS = {"const": 0, "get": 2, "eq": 3, "not": 4,
           "and": 5, "or": 6, "if": 7}

    def __init__(self, spec, *, max_nodes=1000000, max_actions=100000):
        self.spec = spec
        self.types = {t: i for i, t in enumerate(spec.types)}
        self.fields = {f.name: (i, f) for i, f in enumerate(spec.fields)}
        self.predicates = {p.name: p for p in spec.predicates}
        self.max_nodes = max_nodes
        self.max_actions = max_actions
        self.count = 0

    def expression(self, expression, row=None):
        nodes, operands = [], []
        row = {} if row is None else row

        def node(op, typ, args=(), argument=0):
            self.count += 1
            if self.count > self.max_nodes:
                raise UnsupportedNativeGame("native game expression budget exceeded")
            index = len(nodes)
            nodes.append((self.OPS[op], self.types[typ], len(operands),
                          len(args), argument))
            operands.extend(args)
            return index

        def emit(e, env, stack):
            op, typ, args = e.op, e.typ, e.args
            if op == "var":
                try:
                    return env[args[0]]
                except KeyError:
                    return node("const", typ, argument=row[args[0]])
            if op == "const":
                return node(op, typ, argument=args[0])
            if op == "get":
                try:
                    i = self.fields[args[0]][0]
                except KeyError as exc:
                    raise UnsupportedNativeGame("derived path fields unsupported") from exc
                return node(op, typ, tuple(emit(a, env, stack) for a in args[1:]), i)
            if op == "pred":
                name = args[0]
                if name in stack:
                    raise UnsupportedNativeGame("recursive native predicates unsupported")
                p = self.predicates[name]
                bound = {k: emit(a, env, stack)
                         for (k, _), a in zip(p.params, args[1:])}
                return emit(p.body, bound, stack + (name,))
            if op in ("exists", "forall"):
                var, domain, body = args
                values = tuple(emit(body, dict(env, **{
                    var: node("const", domain, argument=i)}), stack)
                    for i in range(self.spec.size(domain)))
                if not values:
                    return node("const", "Bool", argument=int(op == "forall"))
                return node("or" if op == "exists" else "and", "Bool", values)
            if op in ("eq", "not", "and", "or", "if"):
                return node(op, typ, tuple(emit(a, env, stack) for a in args))
            raise UnsupportedNativeGame("unsupported native expression: " + op)

        root = emit(expression, {}, ())
        if root != len(nodes) - 1:
            truth = node("const", "Bool", argument=1)
            node("if", expression.typ, (truth, root, root))
        return tuple(nodes), tuple(operands)

    def fixed_cell(self, field, indices, row):
        cell = 0
        for typ, e in zip(field.args, indices):
            if e.op == "var":
                value = row[e.args[0]]
            elif e.op == "const":
                value = e.args[0]
            else:
                raise UnsupportedNativeGame("dynamic write target unsupported")
            cell = cell * self.spec.size(typ) + value
        return cell

    def compile(self):
        spec = self.spec
        if spec.search is None or spec.refresh or spec.paths:
            raise UnsupportedNativeGame("native search requires explicit search and no refresh/path fields")
        limit, wins, features = spec.search
        if sum(prod(spec.size(t) for _, t in r.params)
               for r in spec.rules) > self.max_actions:
            raise UnsupportedNativeGame("native grounded action budget exceeded")
        fields = [(self.types[f.returns], tuple(self.types[t] for t in f.args), f.initial)
                  for f in spec.fields]
        actions = []
        for rule in spec.rules:
            if len(rule.outcomes) != 1 or rule.outcomes[0].when != Expr("const", "Bool", (1,)):
                raise UnsupportedNativeGame("native search requires unconditional deterministic outcomes")
            outcome = rule.outcomes[0]
            for values in product(*(range(spec.size(t)) for _, t in rule.params)):
                row = dict(zip((k for k, _ in rule.params), values))
                writes = []
                for effect in outcome.effects:
                    i, f = self.fields[effect.field]
                    cell = self.fixed_cell(f, effect.at, row)
                    writes.append((i, cell, self.expression(effect.value, row)))
                guard = self.expression(rule.guard, row)
                # A guard-false grounding may still contain aliased writes.
                # Preserve the ID, but reject this subset at compile time
                # rather than silently deleting a possibly executable action.
                if len({(i, cell) for i, cell, _ in writes}) != len(writes):
                    raise UnsupportedNativeGame("aliased grounded write target")
                ensures = None if rule.ensures is None else self.expression(rule.ensures, row)
                actions.append((row[rule.by], guard, writes, ensures))
        invariant = None
        if spec.invariants:
            invariant = self.expression(Expr("and", "Bool", tuple(spec.invariants.values())))
        return GameProgram(domains=[spec.size(t) for t in spec.types],
                           bool_type=self.types["Bool"], player_type=self.types["Agent"],
                           fields=fields, actions=actions, max_length=limit,
                           controller=self.expression(spec.controller),
                           terminal=self.expression(spec.terminal),
                           wins=[self.expression(e) for e in wins],
                           invariant=invariant,
                           features=[(self.expression(e), w) for e, w in features])
