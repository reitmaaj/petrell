"""Finite categorical reference evaluator, with native Boolean operations."""
from itertools import product
from math import prod

from cat89 import FinSet


class EvaluationLimit(RuntimeError):
    pass


def index_of(spec, types, indices):
    result = 0
    for typ, index in zip(types, indices):
        result = result * spec.size(typ) + index
    return result


class Evaluator:
    def __init__(self, spec, category, values):
        self.spec = spec
        self.category = category
        self.logic = category.logic()
        self.tables = {}
        for field, table in zip(spec.fields, values):
            self.tables[field.name] = (field.args, self.function(field.returns, table))
        self.derived = {}
        self.close_predicates()

    def function(self, typ, values):
        values = tuple(values)
        if len(values) > self.spec.max_cells:
            raise EvaluationLimit("query exceeds cell budget")
        return self.category.function(self.category.ordinal(len(values)),
                                      self.category.ordinal(self.spec.size(typ)), values)

    def rows(self, params, fixed=None):
        fixed = {} if fixed is None else fixed
        domains = [range(self.spec.size(t)) if k not in fixed else (fixed[k],)
                   for k, t in params]
        if prod(len(d) for d in domains) > self.spec.max_cells:
            raise EvaluationLimit("parameter space exceeds cell budget")
        return tuple(dict(zip((k for k, _ in params), row)) for row in product(*domains))

    def lookup(self, table, exprs, rows, actor):
        types, function = table
        vectors = [self.eval(e, rows, actor).values() for e in exprs]
        indices = tuple(index_of(self.spec, types, (v[i] for v in vectors))
                        for i in range(len(rows)))
        projection = self.category.function(self.category.ordinal(len(rows)),
                                            function.dom, indices)
        return function @ projection

    def quantifier(self, expr, rows, actor):
        var, typ, body = expr.args
        n = self.spec.size(typ)
        if len(rows) * n > self.spec.max_cells:
            raise EvaluationLimit("quantifier exceeds cell budget")
        extended = tuple(dict(row, **{var: j}) for row in rows for j in range(n))
        predicate = self.eval(body, extended, actor)
        projection = self.category.function(predicate.dom, self.category.ordinal(len(rows)),
                                            tuple(i for i in range(len(rows)) for _ in range(n)))
        return getattr(self.logic, expr.op)(projection, predicate)

    def eval(self, expr, rows, actor=None):
        op, args = expr.op, expr.args
        if op == "const":
            return self.function(expr.typ, (args[0],) * len(rows))
        if op == "var":
            return self.function(expr.typ, (row[args[0]] for row in rows))
        if op in ("get", "pred"):
            tables = self.tables if op == "get" else self.derived
            return self.lookup(tables[args[0]], args[1:], rows, actor)
        if op == "obs":
            return self.eval(self.spec.observations[args[0]],
                             tuple({"self": row[actor]} for row in rows))
        if op in ("exists", "forall"):
            return self.quantifier(expr, rows, actor)
        operands = [self.eval(a, rows, actor) for a in args]
        if op == "if":
            return self.function(expr.typ, (y if flag else n for flag, y, n in
                zip(*(operand.values() for operand in operands))))
        if op == "eq":
            return self.logic.characteristic(a == b for a, b in
                                             zip(operands[0].values(), operands[1].values()))
        if op == "not":
            return self.logic.negate(operands[0])
        operation = self.logic.meet if op == "and" else self.logic.join
        result = operands[0]
        for other in operands[1:]:
            result = operation(result, other)
        return result

    def scalar(self, expr, row=None, actor=None):
        return self.eval(expr, ({ } if row is None else row,), actor)(0)

    def close_predicates(self):
        if not self.spec.predicates:
            return
        definitions = [(p, self.rows(p.params)) for p in self.spec.predicates]
        size = sum(len(rows) for _, rows in definitions)

        def unpack(values):
            offset = 0
            tables = {}
            for p, rows in definitions:
                end = offset + len(rows)
                tables[p.name] = (tuple(t for _, t in p.params),
                                  self.function("Bool", values[offset:end]))
                offset = end
            return tables

        def step(current):
            self.derived = unpack(current.values())
            values = []
            for p, rows in definitions:
                values.extend(self.eval(p.body, rows).values())
            return self.function("Bool", values)

        bottom = self.logic.bottom(self.category.ordinal(size))
        fixed, _ = self.category.fixed_point(bottom, step, size + 1)
        self.derived = unpack(fixed.values())
