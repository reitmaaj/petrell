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

    def __init__(self, spec, *, max_nodes=2000000, max_actions=100000):
        self.spec = spec
        self.types = {t: i for i, t in enumerate(spec.types)}
        self.fields = {f.name: (i, f) for i, f in enumerate(spec.fields)}
        self.predicates = {p.name: p for p in spec.predicates}
        self.max_nodes = max_nodes
        self.max_actions = max_actions
        self.count = 0
        self.cache = {}
        self.free_cache = {}

    def free_variables(self, e):
        if e not in self.free_cache:
            if e.op == "var":
                names = {e.args[0]}
            elif e.op in ("exists", "forall"):
                names = self.free_variables(e.args[2]) - {e.args[0]}
            else:
                names = set().union(*(self.free_variables(a) for a in e.args
                                      if isinstance(a, Expr)))
            self.free_cache[e] = frozenset(names)
        return self.free_cache[e]

    def expression(self, expression, row=None):
        nodes, operands = [], []
        constants = {}
        interned = {}
        row = {} if row is None else row
        key = expression, tuple((v, row[v]) for v in sorted(self.free_variables(expression)))
        if key in self.cache:
            return self.cache[key]

        def node(op, typ, args=(), argument=0):
            if op == "get":
                field = self.spec.fields[argument]
                if not field.mutable and all(i in constants for i in args):
                    value = 0
                    for domain, i in zip(field.args, args):
                        value = value * self.spec.size(domain) + constants[i]
                    op, args, argument = "const", (), field.initial[value]
            elif op == "eq" and all(i in constants for i in args):
                op, argument, args = "const", int(constants[args[0]] == constants[args[1]]), ()
            elif op == "not" and args[0] in constants:
                op, argument, args = "const", 1 - constants[args[0]], ()
            elif op in ("and", "or"):
                neutral = int(op == "and")
                if any(i in constants and constants[i] != neutral for i in args):
                    op, argument, args = "const", 1 - neutral, ()
                else:
                    args = tuple(i for i in args if i not in constants)
                    if not args:
                        op, argument = "const", neutral
                    elif len(args) == 1:
                        return args[0]
            elif op == "if" and args[0] in constants:
                return args[1] if constants[args[0]] else args[2]
            signature = op, typ, args, argument
            if signature in interned:
                return interned[signature]
            self.count += 1
            if self.count > self.max_nodes:
                raise UnsupportedNativeGame("native game expression budget exceeded")
            index = len(nodes)
            nodes.append((self.OPS[op], self.types[typ], len(operands),
                          len(args), argument))
            operands.extend(args)
            interned[signature] = index
            if op == "const":
                constants[index] = argument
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
        # Compact away unused nodes, including branches eliminated by
        # constant folding. The final node must identify the result.
        live = set()
        todo = [root]
        while todo:
            i = todo.pop()
            if i in live:
                continue
            live.add(i)
            _, _, first, count, _ = nodes[i]
            todo.extend(operands[first:first + count])
        remap, compact, args = {}, [], []
        for i in sorted(live):
            op, typ, first, count, argument = nodes[i]
            remap[i] = len(compact)
            compact.append((op, typ, len(args), count, argument))
            args.extend(remap[j] for j in operands[first:first + count])
        result = tuple(compact), tuple(args)
        self.cache[key] = result
        return result

    def fixed_value(self, e, row):
        if e.op == "var":
            return row[e.args[0]]
        if e.op == "const":
            return e.args[0]
        if e.op == "get":
            _, field = self.fields[e.args[0]]
            if field.mutable:
                raise UnsupportedNativeGame("dynamic write target unsupported")
            cell = self.fixed_cell(field, e.args[1:], row)
            return field.initial[cell]
        raise UnsupportedNativeGame("dynamic write target unsupported")

    def fixed_cell(self, field, indices, row):
        cell = 0
        for typ, e in zip(field.args, indices):
            value = self.fixed_value(e, row)
            cell = cell * self.spec.size(typ) + value
        return cell

    def compile(self):
        spec = self.spec
        if spec.search is None or spec.refresh or spec.paths:
            raise UnsupportedNativeGame("native search requires explicit search and no refresh/path fields")
        limit, wins, features, no_actions = spec.search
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
                guard = self.expression(rule.guard, row)
                # A statically disabled grounding has no effects. Preserve its
                # action ID, without compiling inaccessible aliased writes.
                if guard[0] == ((0, self.types["Bool"], 0, 0, 0),):
                    actions.append((row[rule.by], guard, [], None))
                    continue
                writes = []
                for effect in outcome.effects:
                    i, f = self.fields[effect.field]
                    cell = self.fixed_cell(f, effect.at, row)
                    writes.append((i, cell, self.expression(effect.value, row)))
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
                           features=[(self.expression(e), w) for e, w in features],
                           terminal_no_actions=no_actions,
                           mutable_fields=[int(f.mutable) for f in spec.fields])
