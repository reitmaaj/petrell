"""Finite categorical evaluation with dependency-ordered incremental closure."""
from collections import OrderedDict, deque
from itertools import product
from math import prod
from types import MappingProxyType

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


class InferencePlan:
    """One reusable plan per specification and native category.

    Only state-independent data live here. Domain caches are bounded;
    evaluators never retain predecessors or historical world tables.
    """
    def __init__(self, spec, category):
        self.spec = spec
        self.category = category
        self.logic = category.logic()
        self.metrics = None
        self._domains = OrderedDict()
        self._row_count = 0
        self._ordinals = {}
        self._projections = OrderedDict()
        self._projection_cells = 0
        self._path_solvers = {}
        self.guards = {rule.name: tuple((term, free_variables(term, rule.by))
                                       for term in conjuncts(rule.guard))
                       for rule in spec.rules}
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
        domains = [range(self.spec.size(t)) if k not in fixed else (fixed[k],)
                   for k, t in params]
        count = prod(len(d) for d in domains)
        if count > self.spec.max_cells:
            raise EvaluationLimit("parameter space exceeds cell budget")
        names = tuple(k for k, _ in params)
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

    def vector(self, expr, rows, actor):
        # A variable or constant is already an index vector. Avoid creating
        # an intermediate native function only to copy it straight back.
        if expr.op == "var":
            return tuple(row[expr.args[0]] for row in rows)
        if expr.op == "const":
            return (expr.args[0],) * len(rows)
        return self.eval(expr, rows, actor).values()

    def lookup(self, table, exprs, rows, actor):
        types, function = table
        indices = [0] * len(rows)
        for typ, expr in zip(types, exprs):
            size = self.spec.size(typ)
            indices = [i * size + v for i, v in
                       zip(indices, self.vector(expr, rows, actor))]
        projection = self.category.function(self.plan.ordinal(len(rows)),
                                            function.dom, indices)
        return function @ projection

    def quantifier(self, expr, rows, actor):
        var, typ, body = expr.args
        n = self.spec.size(typ)
        if len(rows) * n > self.spec.max_cells:
            raise EvaluationLimit("quantifier exceeds cell budget")
        extended = tuple(dict(row, **{var: j}) for row in rows for j in range(n))
        predicate = self.eval(body, extended, actor)
        projection = self.plan.quantifier_projection(len(rows), n)
        return getattr(self.logic, expr.op)(projection, predicate)

    def eval(self, expr, rows, actor=None):
        if expr.op == "eq":
            a, b = (self.vector(x, rows, actor) for x in expr.args)
            return self.function("Bool", (int(x == y) for x, y in zip(a, b)))
        if expr.op == "if":
            flags, yes, no = (self.vector(x, rows, actor) for x in expr.args)
            return self.function(expr.typ, (y if flag else n for flag, y, n in
                                           zip(flags, yes, no)))
        return super().eval(expr, rows, actor)

    def scalar(self, expr, row=None, actor=None):
        key = (expr, tuple(sorted(row.items())) if row is not None else (), actor)
        if key in self._scalars:
            self._scalars.move_to_end(key)
            return self._scalars[key]
        value = super().scalar(expr, row, actor)
        if len(self._scalars) >= 512:
            self._scalars.popitem(last=False)
        self._scalars[key] = value
        return value

    def batched_values(self, expr, rows, actor=None):
        """Bound intermediate products; scalar evaluation remains the limit."""
        if not rows:
            return ()
        try:
            return self.eval(expr, rows, actor).values()
        except EvaluationLimit:
            if len(rows) == 1:
                raise
            mid = len(rows) // 2
            return (self.batched_values(expr, rows[:mid], actor) +
                    self.batched_values(expr, rows[mid:], actor))

    def admissible_rows(self, rule, fixed):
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
            return self.function("Bool", (v for p, rows in definitions
                                          for v in self.eval(p.body, rows).values()))

        bottom = self.logic.bottom(self.plan.ordinal(size))
        fixed, _ = self.category.fixed_point(bottom, step, size + 1)
        unpack(fixed.values())
