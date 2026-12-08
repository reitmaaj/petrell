"""Finite categorical evaluation with dependency-ordered incremental closure."""
from collections import OrderedDict, deque
from itertools import product
from math import prod
from operator import and_, eq, or_
from types import MappingProxyType

from cat89.expression import quantify as native_quantify
from cat89.core import BudgetExhausted
from cat89.query import EqualityIndex, GuardOrder, distinct, parameter_rows

from .native_expression import NativeExpressions
from .schema import Expr


class EvaluationLimit(RuntimeError):
    pass


def index_of(spec, types, indices):
    result = 0
    for typ, index in zip(types, indices):
        result = result * spec.size(typ) + index
    return result


class ReferenceEvaluator:
    def __init__(self, spec, category, values):
        self.spec = spec
        self.category = category
        self.logic = category.logic()
        self.tables = {}
        for field, table in zip(spec.fields, values):
            self.tables[field.name] = (field.args, self.function(field.returns, table))
        for path in spec.paths:
            self.tables[path.name] = ((path.family, path.vertex),
                                      self.function(path.distance, self.path_ranks(path)))
        self.derived = {}
        self.close_predicates()

    def path_ranks(self, path):
        """Independent reverse BFS, matching the first-discovery LFP ranks."""
        n = self.spec.size(path.vertex)
        source, target, enabled, seeds = (
            self.tables[k][1].values() for k in
            (path.source, path.target, path.enabled, path.seed))
        incoming = [[] for _ in range(n)]
        for s, t, yes in zip(source, target, enabled):
            if yes:
                incoming[t].append(s)
        result = []
        for seed in seeds:
            distances = [n] * n
            distances[seed] = 0
            todo = deque([seed])
            while todo:
                here = todo.popleft()
                for other in incoming[here]:
                    if distances[other] == n:
                        distances[other] = distances[here] + 1
                        todo.append(other)
            result.extend(distances)
        return tuple(result)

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


def dependencies(expr):
    """Field and predicate references, including nested lookup arguments."""
    fields, predicates = set(), set()
    todo = [expr]
    while todo:
        node = todo.pop()
        if node.op == "get":
            fields.add(node.args[0])
        elif node.op == "pred":
            predicates.add(node.args[0])
        todo.extend(a for a in node.args if isinstance(a, Expr))
    return frozenset(fields), frozenset(predicates)


def components(graph):
    """Iterative Kosaraju; dependencies precede their consumers."""
    visited, finish = set(), []
    for root in graph:
        if root in visited:
            continue
        visited.add(root)
        stack = [(root, iter(graph[root]))]
        while stack:
            name, children = stack[-1]
            child = next(children, None)
            if child is None:
                finish.append(name)
                stack.pop()
            elif child not in visited:
                visited.add(child)
                stack.append((child, iter(graph[child])))
    reverse = {name: [] for name in graph}
    for name, children in graph.items():
        for child in children:
            reverse[child].append(name)
    visited, groups = set(), []
    for root in reversed(finish):
        if root in visited:
            continue
        visited.add(root)
        todo, group = [root], []
        while todo:
            name = todo.pop()
            group.append(name)
            for child in reverse[name]:
                if child not in visited:
                    visited.add(child)
                    todo.append(child)
        groups.append(tuple(sorted(group)))
    return tuple(reversed(groups))


def free_variables(expr, actor=None):
    """Free variables of a typed expression (obs depends on its viewer)."""
    if expr.op == "var":
        return frozenset(expr.args)
    if expr.op == "obs":
        return frozenset((actor,))
    if expr.op in ("exists", "forall"):
        return free_variables(expr.args[2], actor) - {expr.args[0]}
    return frozenset().union(*(free_variables(a, actor) for a in expr.args
                              if isinstance(a, Expr)))


def conjuncts(expr):
    if expr.op == "and":
        return tuple(term for arg in expr.args for term in conjuncts(arg))
    return (expr,)


class ExpressionPlan:
    """Hash-cons typed expression DAGs without recursively hashing at runtime."""

    def __init__(self):
        self._identities = {}
        self._nodes = {}
        self._metadata = []
        self._joins = {}

    def node(self, expr):
        ident = id(expr)
        if ident in self._identities:
            return self._identities[ident][1]
        args = tuple(("node", self.node(a)) if isinstance(a, Expr) else ("literal", a)
                     for a in expr.args)
        key = (expr.op, expr.typ, args)
        if key not in self._nodes:
            self._nodes[key] = len(self._metadata)
            variables = free_variables(expr)
            self._metadata.append((tuple(sorted(v for v in variables if v is not None)),
                                   None in variables))
        node = self._nodes[key]
        # Keep the object alive, so Python cannot reuse its identity.
        self._identities[ident] = (expr, node)
        return node

    def scalar_key(self, node, row, actor):
        names, observation = self._metadata[node]
        return (node, tuple(row[k] for k in names), row[actor] if observation else None)

    def join(self, expr, actor):
        """Recognize separable equalities in a positive existential conjunction.

        Each key consists of an outer expression and a witness-only
        expression. Other terms remain exact residual tests. Universal
        quantifiers and nonseparable expressions take the general path.
        """
        key = (self.node(expr), actor)
        if key in self._joins:
            return self._joins[key]
        var, typ, body = expr.args
        outer, inner, residual, keys = [], [], [], []
        for term in conjuncts(body):
            variables = free_variables(term, actor)
            if var not in variables:
                outer.append(term)
                continue
            if variables <= {var}:
                inner.append(term)
                continue
            if term.op == "eq":
                x, y = term.args
                xv, yv = free_variables(x, actor), free_variables(y, actor)
                if xv <= {var} and var not in yv:
                    keys.append((y, x))
                    continue
                if yv <= {var} and var not in xv:
                    keys.append((x, y))
                    continue
            residual.append(term)
        plan = (tuple(keys), tuple(outer), tuple(inner), tuple(residual)) if keys else None
        self._joins[key] = plan
        return plan


class VectorEvaluation:
    """One bounded physical evaluation frame.

    Ordinal vectors implement finite maps extensionally. Native morphisms
    remain the storage, fixed-point and public evaluation boundary; this
    frame avoids constructing a native morphism for each intermediate.
    Memoization is local to the frame, plus a bounded scalar cache in its
    immutable evaluator. No historical evaluator is retained.
    """

    def __init__(self, evaluator):
        self.e = evaluator
        self.plan = evaluator.plan
        self.memo = {}
        self.cells = 0

    def values(self, expr, rows, actor=None):
        if len(rows) > self.e.spec.max_cells:
            raise EvaluationLimit("query exceeds cell budget")
        node = self.plan.expressions.node(expr)
        scalar = len(rows) == 1
        if scalar:
            key = self.plan.expressions.scalar_key(node, rows[0], actor)
            cached = self.e._scalars.get(key)
            if cached is not None:
                self.e._scalars.move_to_end(key)
                self.plan.count("scalar_cache_hits")
                return (cached,)
        else:
            key = (node, id(rows), actor)
            cached = self.memo.get(key)
            if cached is not None:
                self.plan.count("vector_cache_hits")
                return cached[1]
        result = self.compute(expr, rows, actor)
        if scalar:
            if len(self.e._scalars) >= 1024:
                self.e._scalars.popitem(last=False)
            self.e._scalars[key] = result[0]
        else:
            # Retain row identity only within this bounded frame.
            if (len(self.memo) >= 256 or
                    self.cells + len(result) > 2 * self.e.spec.max_cells):
                self.memo.clear()
                self.cells = 0
            self.memo[key] = (rows, result)
            self.cells += len(result)
        return result

    def compute(self, expr, rows, actor):
        if self.plan.native_expressions is None:
            return self.compute_python(expr, rows, actor)
        if expr.op == "obs":
            return self.values(self.e.spec.observations[expr.args[0]],
                               tuple({"self": row[actor]} for row in rows))
        if expr.op in ("exists", "forall"):
            return self.quantify(expr, rows, actor)
        self.plan.count("native_expression_calls")
        return self.plan.native_expressions.evaluate(self, expr, rows, actor)

    def compute_python(self, expr, rows, actor):
        """Pre-migration vector interpreter retained as a physical oracle."""
        op, args = expr.op, expr.args
        if op == "const":
            return (args[0],) * len(rows)
        if op == "var":
            return tuple(row[args[0]] for row in rows)
        if op in ("get", "pred"):
            tables = self.e.tables if op == "get" else self.e.derived
            types, function = tables[args[0]]
            values = function.values()
            if not types:
                return values * len(rows)
            columns = tuple(self.values(a, rows, actor) for a in args[1:])
            if len(types) == 1:
                return tuple(map(values.__getitem__, columns[0]))
            indices = columns[0]
            for typ, column in zip(types[1:], columns[1:]):
                size = self.e.spec.size(typ)
                indices = tuple(i * size + v for i, v in zip(indices, column))
            return tuple(map(values.__getitem__, indices))
        if op == "obs":
            return self.values(self.e.spec.observations[args[0]],
                               tuple({"self": row[actor]} for row in rows))
        if op in ("exists", "forall"):
            return self.quantify(expr, rows, actor)
        columns = tuple(self.values(a, rows, actor) for a in args)
        if op == "eq":
            return tuple(map(int, map(eq, *columns)))
        if op == "if":
            return tuple(y if flag else n for flag, y, n in zip(*columns))
        if op == "not":
            return tuple(1 - x for x in columns[0])
        operation = and_ if op == "and" else or_
        result = columns[0]
        for other in columns[1:]:
            result = tuple(map(operation, result, other))
        return result

    def quantify(self, expr, rows, actor):
        var, typ, body = expr.args
        n = self.e.spec.size(typ)
        if expr.op == "exists":
            join = self.plan.expressions.join(expr, actor)
            if join is not None:
                return self.indexed_exists(expr, rows, actor, join)
        if len(rows) * n > self.e.spec.max_cells:
            raise EvaluationLimit("quantifier exceeds cell budget")
        if not n:
            if self.plan.native_expressions is not None:
                return native_quantify((), len(rows), n, universal=expr.op == "forall")
            return (int(expr.op == "forall"),) * len(rows)
        extended = tuple(dict(row, **{var: j}) for row in rows for j in range(n))
        values = self.values(body, extended, actor)
        if self.plan.native_expressions is not None:
            return native_quantify(values, len(rows), n, universal=expr.op == "forall")
        reduce = any if expr.op == "exists" else all
        return tuple(int(reduce(values[i:i + n])) for i in range(0, len(values), n))

    def residual_values(self, expr, rows, actor):
        try:
            return self.values(expr, rows, actor)
        except EvaluationLimit:
            if len(rows) <= 1:
                raise
            mid = len(rows) // 2
            return (self.residual_values(expr, rows[:mid], actor) +
                    self.residual_values(expr, rows[mid:], actor))

    def indexed_exists(self, expr, rows, actor, join):
        if self.plan.native_expressions is not None:
            return self.indexed_exists_native(expr, rows, actor, join)
        return self.indexed_exists_python(expr, rows, actor, join)

    def indexed_exists_native(self, expr, rows, actor, join):
        keys, outer, inner, residual = join
        var, typ, _ = expr.args
        cache_key = (self.plan.expressions.node(expr), actor)
        entry = self.e._fibres.get(cache_key)
        if entry is None:
            witnesses = self.e.rows(((var, typ),))
            accepted = tuple(all(flags) for flags in zip(
                *(self.residual_values(t, witnesses, actor) for t in inner))) if inner else (
                    True,) * len(witnesses)
            columns = tuple(self.residual_values(k, witnesses, actor) for _, k in keys)
            index = EqualityIndex(zip(*columns), len(keys), accepted)
            # Charge all indexed key and witness cells, including disabled rows.
            cells = len(witnesses) * (len(keys) + 1)
            while self.e._fibres and (len(self.e._fibres) >= 32 or
                    self.e._fibre_cells + cells > 2 * self.e.spec.max_cells):
                _, (_, old_cells) = self.e._fibres.popitem(last=False)
                self.e._fibre_cells -= old_cells
            if cells <= 2 * self.e.spec.max_cells:
                self.e._fibres[cache_key] = index, cells
                self.e._fibre_cells += cells
            self.plan.count("join_index_rows", len(witnesses))
        else:
            index, _ = entry
            self.e._fibres.move_to_end(cache_key)
            self.plan.count("join_index_reuses")
        accepted = tuple(all(flags) for flags in zip(
            *(self.residual_values(t, rows, actor) for t in outer))) if outer else (
                True,) * len(rows)
        columns = tuple(self.residual_values(k, rows, actor) for k, _ in keys)
        probe = index.probe(zip(*columns), accepted)
        self.plan.count("indexed_quantifiers")
        self.plan.count("native_join_probes", len(rows))
        if not residual:
            return probe.exists()
        result = [0] * len(rows)
        for owners, witnesses in probe.batches(self.e.spec.max_cells):
            batch = tuple(dict(rows[i], **{var: witness})
                          for i, witness in zip(owners, witnesses))
            flags = tuple(all(bits) for bits in zip(
                *(self.residual_values(t, batch, actor) for t in residual)))
            for i, flag in zip(owners, flags):
                if flag:
                    result[i] = 1
            self.plan.count("join_residual_rows", len(batch))
        return tuple(result)

    def indexed_exists_python(self, expr, rows, actor, join):
        keys, outer, inner, residual = join
        var, typ, _ = expr.args
        cache_key = (self.plan.expressions.node(expr), actor)
        index = self.e._fibres.get(cache_key)
        if index is None:
            witnesses = self.e.rows(((var, typ),))
            accepted = tuple(all(flags) for flags in zip(
                *(self.residual_values(t, witnesses, actor) for t in inner))) if inner else (
                    True,) * len(witnesses)
            columns = tuple(self.residual_values(k, witnesses, actor) for _, k in keys)
            index = {}
            for j, (flag, values) in enumerate(zip(accepted, zip(*columns))):
                if flag:
                    index.setdefault(values, []).append(j)
            cells = sum(map(len, index.values()))
            while self.e._fibres and (len(self.e._fibres) >= 32 or
                    self.e._fibre_cells + cells > 2 * self.e.spec.max_cells):
                _, old = self.e._fibres.popitem(last=False)
                self.e._fibre_cells -= sum(map(len, old.values()))
            self.e._fibres[cache_key] = index
            self.e._fibre_cells += cells
            self.plan.count("join_index_rows", len(witnesses))
        else:
            self.e._fibres.move_to_end(cache_key)
            self.plan.count("join_index_reuses")
        accepted = tuple(all(flags) for flags in zip(
            *(self.residual_values(t, rows, actor) for t in outer))) if outer else (
                True,) * len(rows)
        columns = tuple(self.residual_values(k, rows, actor) for k, _ in keys)
        result = [0] * len(rows)
        matched, owners = [], []
        self.plan.count("indexed_quantifiers")

        def flush():
            if matched:
                batch = tuple(matched)
                flags = tuple(all(bits) for bits in zip(
                    *(self.residual_values(t, batch, actor) for t in residual)))
                for i, flag in zip(owners, flags):
                    if flag:
                        result[i] = 1
                self.plan.count("join_residual_rows", len(matched))
                matched.clear()
                owners.clear()

        for i, (flag, values) in enumerate(zip(accepted, zip(*columns))):
            if not flag:
                continue
            fibre = index.get(values, ())
            if not residual:
                result[i] = int(bool(fibre))
                continue
            for witness in fibre:
                matched.append(dict(rows[i], **{var: witness}))
                owners.append(i)
                if len(matched) >= self.e.spec.max_cells:
                    flush()
        flush()
        return tuple(result)


class InferencePlan:
    """One reusable plan per specification and native category.

    Only state-independent data live here. Domain caches are bounded;
    evaluators never retain predecessors or historical world tables.
    """
    def __init__(self, spec, category, *, expression_backend="native"):
        self.spec = spec
        self.category = category
        if expression_backend not in ("native", "python"):
            raise ValueError("unknown expression backend")
        self.logic = category.logic()
        self.metrics = None
        self._domains = OrderedDict()
        self._row_count = 0
        self._ordinals = {}
        self._projections = OrderedDict()
        self._projection_cells = 0
        self._path_solvers = {}
        self.expressions = ExpressionPlan()
        self.native_expressions = (NativeExpressions(spec, self.expressions)
                                   if expression_backend == "native" else None)
        self.invariant_dependencies = {k: dependencies(e) for k, e in spec.invariants.items()}
        self.guards = {rule.name: tuple((term, free_variables(term, rule.by))
                                       for term in conjuncts(rule.guard))
                       for rule in spec.rules}
        self.guard_orders = {
            rule.name: GuardOrder(
                tuple(spec.size(t) for _, t in rule.params),
                tuple(tuple(k in variables for k, _ in rule.params)
                      for _, variables in self.guards[rule.name]))
            for rule in spec.rules
        } if expression_backend == "native" else {}
        self._guard_schedules = {}
        definitions = {p.name: p for p in spec.predicates}
        refs = {p.name: dependencies(p.body) for p in spec.predicates}
        graph = {name: tuple(sorted(prefs)) for name, (_, prefs) in refs.items()}
        self.groups = []
        for names in components(graph):
            members = tuple(definitions[name] for name in names)
            fields = frozenset().union(*(refs[name][0] for name in names))
            external = frozenset().union(*(refs[name][1] for name in names)) - set(names)
            recursive = len(names) > 1 or names[0] in graph[names[0]]
            self.groups.append((members, fields, external, recursive))
        self.groups = tuple(self.groups)

    def guard_schedule(self, rule, fixed):
        # The cost model depends only on nominal domains and bound names,
        # not on the state or the number of surviving candidate rows.
        key = rule.name, frozenset(fixed)
        if key not in self._guard_schedules:
            names = tuple(k for k, _ in rule.params)
            terms = self.guards[rule.name]
            order = self.guard_orders[rule.name]
            bound = set(fixed)
            remaining = [True] * len(terms)
            schedule = []
            while len(schedule) < len(terms):
                i = order.choose(remaining, tuple(k in bound for k in names))
                if i is None:
                    raise RuntimeError("incomplete native guard schedule")
                schedule.append(i)
                remaining[i] = False
                bound.update(terms[i][1])
            # Bound even if a trusted caller supplies unusual fixed sets.
            if len(self._guard_schedules) >= 1024:
                self._guard_schedules.clear()
            self._guard_schedules[key] = tuple(schedule)
        return self._guard_schedules[key]

    def count(self, key, amount=1):
        if self.metrics is not None:
            self.metrics[key] += amount

    def ordinal(self, n):
        # FinSet objects are interned anyway; bound the Python wrapper cache.
        if n not in self._ordinals:
            if len(self._ordinals) >= 256:
                self._ordinals.clear()
            self._ordinals[n] = self.category.ordinal(n)
        return self._ordinals[n]

    def quantifier_projection(self, rows, width):
        key = (rows, width)
        if key in self._projections:
            self._projections.move_to_end(key)
            return self._projections[key]
        count = rows * width
        projection = self.category.function(self.ordinal(count),
                                            self.ordinal(rows),
                                            (i for i in range(rows) for _ in range(width)))
        while self._projections and (len(self._projections) >= 128 or
                                     self._projection_cells + count > 2 * self.spec.max_cells):
            (old_rows, old_width), _ = self._projections.popitem(last=False)
            self._projection_cells -= old_rows * old_width
        self._projections[key] = projection
        self._projection_cells += count
        return projection

    def rows(self, params, fixed=None):
        fixed = {} if fixed is None else fixed
        key = (tuple(params), tuple(sorted(fixed.items())))
        if key in self._domains:
            self._domains.move_to_end(key)
            return self._domains[key]
        names = tuple(k for k, _ in params)
        if self.native_expressions is not None:
            try:
                ordinal_rows = parameter_rows(
                    tuple(self.spec.size(t) for _, t in params),
                    tuple(fixed.get(k) for k in names), self.spec.max_cells)
            except BudgetExhausted as exc:
                raise EvaluationLimit("parameter space exceeds cell budget") from exc
            count = len(ordinal_rows)
            rows = tuple(MappingProxyType(dict(zip(names, row))) for row in ordinal_rows)
        else:
            domains = [range(self.spec.size(t)) if k not in fixed else (fixed[k],)
                       for k, t in params]
            count = prod(len(d) for d in domains)
            if count > self.spec.max_cells:
                raise EvaluationLimit("parameter space exceeds cell budget")
            rows = tuple(MappingProxyType(dict(zip(names, row)))
                         for row in product(*domains))
        while self._domains and (len(self._domains) >= 128 or
                                 self._row_count + count > 2 * self.spec.max_cells):
            _, old = self._domains.popitem(last=False)
            self._row_count -= len(old)
        self._domains[key] = rows
        self._row_count += count
        return rows


class Evaluator(ReferenceEvaluator):
    """Reuse complete immutable tables; restart dirty recursive SCCs at bottom."""
    def __init__(self, spec, category, values, *, plan=None, previous=None):
        self.spec = spec
        self.category = category
        self.plan = InferencePlan(spec, category) if plan is None else plan
        if self.plan.spec is not spec or self.plan.category is not category:
            raise ValueError("foreign inference plan")
        if previous is not None and previous.plan is not self.plan:
            raise ValueError("foreign predecessor evaluator")
        self.logic = self.plan.logic
        self.plan.count("evaluators")
        self.values = values
        self._scalars = OrderedDict()
        self._fibres = OrderedDict()
        self._fibre_cells = 0
        self._invariant_results = {}
        self.tables = {}
        changed = set()
        for i, (field, table) in enumerate(zip(spec.fields, values)):
            if previous is not None and (table is previous.values[i] or
                                         table == previous.values[i]):
                self.plan.count("field_tables_reused")
                self.tables[field.name] = previous.tables[field.name]
            else:
                self.plan.count("field_tables_built")
                changed.add(field.name)
                self.tables[field.name] = (field.args, self.function(field.returns, table))
        for path in spec.paths:
            if previous is not None and path.enabled not in changed:
                self.tables[path.name] = previous.tables[path.name]
                self.plan.count("path_tables_reused")
                continue
            table = self.function(path.distance, self.path_ranks(path))
            self.plan.count("path_updates")
            if previous is not None and table.equal(previous.tables[path.name][1]):
                self.tables[path.name] = previous.tables[path.name]
            else:
                self.tables[path.name] = ((path.family, path.vertex), table)
                changed.add(path.name)
        self.derived = {}
        self.close_predicates(previous, changed)
        self._clear_expression_cache()
        if previous is not None:
            for k, result in previous._invariant_results.items():
                fields, predicates = self.plan.invariant_dependencies[k]
                if (all(self.tables[f][1] is previous.tables[f][1] for f in fields) and
                        all(self.derived[p][1] is previous.derived[p][1] for p in predicates)):
                    self._invariant_results[k] = result
                    self.plan.count("invariants_reused")

    def path_ranks(self, path):
        if path.name not in self.plan._path_solvers:
            n = self.spec.size(path.vertex)
            source, target, seeds = (self.tables[k][1] for k in
                                     (path.source, path.target, path.seed))
            solver = self.category.reachability(self.plan.ordinal(self.spec.size(path.family)),
                                                source, target)
            seed = self.logic.characteristic(i == s for s in seeds.values() for i in range(n))
            self.plan._path_solvers[path.name] = (solver, seed)
        solver, seed = self.plan._path_solvers[path.name]
        n = self.spec.size(path.vertex)
        ranks = solver.distances(seed, self.tables[path.enabled][1])
        return tuple(n if rank is None else rank for rank in ranks)

    def function(self, typ, values):
        values = tuple(values)
        if len(values) > self.spec.max_cells:
            raise EvaluationLimit("query exceeds cell budget")
        return self.category.function(self.plan.ordinal(len(values)),
                                      self.plan.ordinal(self.spec.size(typ)), values)

    def rows(self, params, fixed=None):
        return self.plan.rows(params, fixed)

    def _clear_expression_cache(self):
        # Recursive approximants are not immutable final predicate tables.
        self._scalars.clear()
        self._fibres.clear()
        self._fibre_cells = 0

    def vector(self, expr, rows, actor=None):
        return VectorEvaluation(self).values(expr, rows, actor)

    def eval(self, expr, rows, actor=None):
        return self.function(expr.typ, self.vector(expr, rows, actor))

    def scalar(self, expr, row=None, actor=None):
        return self.vector(expr, ({} if row is None else row,), actor)[0]

    def invariant(self, name):
        if name not in self._invariant_results:
            self._invariant_results[name] = self.scalar(self.spec.invariants[name])
            self.plan.count("invariant_evaluations")
        return self._invariant_results[name]

    def batched_values(self, expr, rows, actor=None):
        """Bound intermediate products; scalar evaluation remains the limit."""
        if not rows:
            return ()
        try:
            return self.vector(expr, rows, actor)
        except EvaluationLimit:
            if len(rows) == 1:
                raise
            mid = len(rows) // 2
            return (self.batched_values(expr, rows[:mid], actor) +
                    self.batched_values(expr, rows[mid:], actor))

    def admissible_rows(self, rule, fixed):
        if self.plan.native_expressions is not None:
            return self.admissible_rows_native(rule, fixed)
        return self.admissible_rows_python(rule, fixed)

    def admissible_rows_native(self, rule, fixed):
        params = rule.params
        if any(self.spec.size(t) == 0 for _, t in params):
            return ()
        rows = (dict(fixed),)
        bound = set(fixed)
        terms = self.plan.guards[rule.name]
        names = tuple(k for k, _ in params)
        for i in self.plan.guard_schedule(rule, fixed):
            if not rows:
                break
            term, variables = terms[i]
            projected = tuple(k for k in names if k in variables)
            additions = tuple((k, t) for k, t in params
                              if k in variables and k not in bound)
            rows = self._extend(rows, additions)
            if not rows:
                return ()
            keys = tuple(tuple(row[k] for k in projected) for row in rows)
            # Full projections preserve uniqueness by construction: all
            # rows start unique, extension is a disjoint product, filters
            # only remove rows. A singleton also needs no index.
            if len(rows) == 1 or (bound.union(k for k, _ in additions)
                                  <= set(projected)):
                projections = tuple(dict(zip(projected, key)) for key in keys)
                self.plan.count("guard_bindings", len(projections))
                flags = self.batched_values(term, projections, rule.by)
                rows = tuple(row for row, flag in zip(rows, flags) if flag)
            else:
                reps, owners = distinct(keys, len(projected))
                projections = tuple(dict(zip(projected, keys[j])) for j in reps)
                self.plan.count("guard_bindings", len(projections))
                self.plan.count("native_distinct_calls")
                flags = self.batched_values(term, projections, rule.by)
                rows = tuple(row for row, owner in zip(rows, owners) if flags[owner])
            bound.update(variables)
        if not rows:
            return ()
        rows = self._extend(rows, tuple((k, t) for k, t in params if k not in bound))
        keys = sorted(tuple(row[k] for k in names) for row in rows)
        return tuple(dict(zip(names, key)) for key in keys)

    def admissible_rows_python(self, rule, fixed):
        """Evaluate conjunctions as finite joins on partial parameter bindings.

        Each conjunct introduces only its unbound free variables. Evaluate
        it once per distinct projected binding and retain the satisfying
        extensions. Return the original canonical parameter order.
        """
        params = rule.params
        if any(self.spec.size(t) == 0 for _, t in params):
            return ()
        rows = (dict(fixed),)
        bound = set(fixed)
        terms = list(self.plan.guards[rule.name])
        while terms and rows:
            # Choose the smallest projected parameter extension first;
            # declaration order breaks ties deterministically.
            def cost(item):
                term, variables = item
                return prod(self.spec.size(t) for k, t in params
                            if k in variables and k not in bound)
            i = min(range(len(terms)), key=lambda j: cost(terms[j]))
            term, variables = terms.pop(i)
            projected = tuple(k for k, _ in params if k in variables)
            additions = tuple((k, t) for k, t in params
                              if k in variables and k not in bound)
            rows = self._extend(rows, additions)
            distinct = {}
            keys = []
            for row in rows:
                key = tuple(row[k] for k in projected)
                keys.append(key)
                if key not in distinct:
                    distinct[key] = dict(zip(projected, key))
            self.plan.count("guard_bindings", len(distinct))
            flags = self.batched_values(term, tuple(distinct.values()), rule.by)
            accepted = {key for key, flag in zip(distinct, flags) if flag}
            rows = tuple(row for row, key in zip(rows, keys) if key in accepted)
            bound.update(variables)
        if not rows:
            return ()
        rows = self._extend(rows, tuple((k, t) for k, t in params if k not in bound))
        names = tuple(k for k, _ in params)
        keys = sorted(tuple(row[k] for k in names) for row in rows)
        return tuple(dict(zip(names, key)) for key in keys)

    def _extend(self, rows, params):
        if not params:
            return rows
        extensions = self.rows(params)
        if len(rows) * len(extensions) > self.spec.max_cells:
            raise EvaluationLimit("parameter space exceeds cell budget")
        return tuple(dict(row, **extra) for row in rows for extra in extensions)

    def close_predicates(self, previous=None, changed=()):
        dirty = set()
        for members, fields, external, recursive in self.plan.groups:
            if previous is not None and not (fields.intersection(changed) or
                                             external.intersection(dirty)):
                self.plan.count("predicates_reused", len(members))
                for p in members:
                    self.derived[p.name] = previous.derived[p.name]
                continue
            if recursive:
                self._close_component(members)
            else:
                p = members[0]
                self.plan.count("predicate_evaluations")
                self._clear_expression_cache()
                self.derived[p.name] = (tuple(t for _, t in p.params),
                                        self.eval(p.body, self.rows(p.params)))
            for p in members:
                if previous is not None and self.derived[p.name][1].equal(
                        previous.derived[p.name][1]):
                    self.derived[p.name] = previous.derived[p.name]
                else:
                    dirty.add(p.name)

    def _close_component(self, members):
        definitions = [(p, self.rows(p.params)) for p in members]
        size = sum(len(rows) for _, rows in definitions)

        def unpack(values):
            offset = 0
            for p, rows in definitions:
                end = offset + len(rows)
                self.derived[p.name] = (tuple(t for _, t in p.params),
                                        self.function("Bool", values[offset:end]))
                offset = end

        def step(current):
            self.plan.count("recursive_passes")
            self.plan.count("predicate_evaluations", len(members))
            unpack(current.values())
            self._clear_expression_cache()
            return self.function("Bool", (v for p, rows in definitions
                                          for v in self.vector(p.body, rows)))

        bottom = self.logic.bottom(self.plan.ordinal(size))
        fixed, _ = self.category.fixed_point(bottom, step, size + 1)
        unpack(fixed.values())
