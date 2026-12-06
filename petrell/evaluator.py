"""Compiled local inference with bounded snapshot and relation caches."""
from collections import Counter, defaultdict
from .pmr import (Atom, Transition, Var, format_atom, ground, validate,
                  validate_atoms, validate_program, validate_state, variables)


class Relation:
    """Immutable support, with lazy indexes for the bound argument positions."""
    def __init__(self, rows=()):
        self.rows = frozenset(rows)
        self._indexes = {}
        self._ordered = None

    def candidates(self, pattern, binding, ordered):
        if not self.rows:
            return ()
        positions, values = [], []
        for i, term in enumerate(pattern.args):
            if not isinstance(term, Var):
                positions.append(i)
                values.append(term)
            elif term in binding:
                positions.append(i)
                values.append(binding[term])
        if ordered and self._ordered is None:
            self._ordered = tuple(sorted(self.rows, key=format_atom))
        rows = self._ordered if ordered else self.rows
        if not positions:
            return rows
        key = (tuple(positions), ordered)
        index = self._indexes.get(key)
        if index is None:
            index = defaultdict(list)
            for row in rows:
                index[tuple(row.args[i] for i in positions)].append(row)
            self._indexes[key] = index
        return index.get(tuple(values), ())


EMPTY = Relation()


class GrowingRelation(Relation):
    """Scratch relation for one fixed point, never published or cached."""
    def __init__(self):
        super().__init__()
        self.rows = set()

    def extend(self, rows):
        # Only unordered Horn lookups are allowed on a growing relation.
        for (positions, ordered), index in self._indexes.items():
            assert not ordered
            for row in rows:
                index[tuple(row.args[i] for i in positions)].append(row)
        self.rows.update(rows)


def join(patterns, relations, remaining=None, observed=frozenset(), delta=None):
    """Keep PMR pattern/row order; Horn evaluation may anchor at a delta."""
    ordered = remaining is not None
    plan = list(enumerate(patterns))
    if delta is not None:
        plan.insert(0, plan.pop(delta[0]))
    binding = {}

    def candidates(pos):
        i, pattern = plan[pos]
        relation = delta[1] if delta is not None and i == delta[0] else relations.get(pattern.signature, EMPTY)
        linear = ordered and pattern.signature not in observed
        for fact in relation.candidates(pattern, binding, ordered):
            if linear and remaining[fact] <= 0:
                continue
            added = []
            for term, value in zip(pattern.args, fact.args):
                if isinstance(term, Var):
                    if term not in binding:
                        binding[term] = value
                        added.append(term)
                    elif binding[term] != value:
                        break
                elif term != value:
                    break
            else:
                if linear:
                    remaining[fact] -= 1
                try:
                    yield
                finally:
                    if linear:
                        remaining[fact] += 1
                    for term in added:
                        del binding[term]
                continue
            for term in added:
                del binding[term]

    if not plan:
        yield {}
        return
    # Each suspended iterator owns one level's bindings and resource
    # reservation. An explicit DFS stack avoids Python recursion limits.
    stack = [candidates(0)]
    try:
        while stack:
            try:
                next(stack[-1])
            except StopIteration:
                stack.pop()
                continue
            if len(stack) == len(plan):
                yield binding.copy()
            else:
                stack.append(candidates(len(stack)))
    finally:
        for frame in reversed(stack):
            frame.close()



def dependency_groups(clauses):
    """Compile IDB SCCs in dependency-first order (iterative Kosaraju)."""
    heads = {c.head.signature for c in clauses}
    edges = {h: set() for h in heads}
    reverse = {h: set() for h in heads}
    for c in clauses:
        h = c.head.signature
        for a in c.body:
            if a.signature in heads:
                edges[h].add(a.signature)
                reverse[a.signature].add(h)
    order, seen = [], set()
    for h in sorted(heads):
        if h in seen:
            continue
        seen.add(h)
        stack = [(h, iter(sorted(edges[h])))]
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                order.append(node)
                stack.pop()
            elif child not in seen:
                seen.add(child)
                stack.append((child, iter(sorted(edges[child]))))
    seen, groups = set(), []
    for h in reversed(order):
        if h in seen:
            continue
        group, stack = {h}, [h]
        seen.add(h)
        while stack:
            for child in reverse[stack.pop()]:
                if child not in seen:
                    seen.add(child)
                    group.add(child)
                    stack.append(child)
        rules = tuple(c for c in clauses if c.head.signature in group)
        inputs = tuple(sorted({a.signature for c in rules for a in c.body} - group))
        seeds, recursive = [], []
        for c in rules:
            positions = tuple(i for i, a in enumerate(c.body) if a.signature in group)
            if positions:
                recursive.append((c, positions))
            else:
                seeds.append(c)
        groups.append((tuple(sorted(group)), inputs, tuple(seeds), tuple(recursive)))
    return tuple(reversed(groups))


def derive_group(group, relations):
    """Evaluate one SCC from scratch using semi-naive delta propagation."""
    heads, _, seeds, recursive = group
    known = {h: GrowingRelation() for h in heads}
    for c in seeds:
        relation = known[c.head.signature]
        relation.extend({ground(c.head, b) for b in join(c.body, relations)} - relation.rows)
    delta = {h: Relation(r.rows) for h, r in known.items() if r.rows}
    local = dict(relations)
    local.update(known)
    while recursive and delta:
        new = {h: set() for h in heads}
        for c, positions in recursive:
            for i in positions:
                change = delta.get(c.body[i].signature)
                if change is not None:
                    new[c.head.signature].update(ground(c.head, b) for b in join(c.body, local, delta=(i, change)))
        delta = {}
        for h, rows in new.items():
            rows.difference_update(known[h].rows)
            if rows:
                known[h].extend(rows)
                delta[h] = Relation(rows)
    return {h: Relation(r.rows) if r.rows else EMPTY for h, r in known.items()}


class Snapshot:
    """An owned pre-state and its evaluated views; never mutated by rewriting."""
    def __init__(self, state, rules, idb, relations):
        self._state = Counter(state)
        self._rules = rules
        self._idb = idb
        self._relations = relations
        self.derived = frozenset(a for h in idb for a in relations[h].rows)
        self._options = None

    def options(self):
        if self._options is None:
            self._options = tuple(self._infer())
        return self._options

    def _infer(self):
        remaining = self._state.copy()
        for number, rule in enumerate(self._rules):
            for binding in join(rule.lhs, self._relations, remaining, self._idb):
                lhs = tuple(ground(a, binding) for a in rule.lhs if a.signature not in self._idb)
                guards = tuple(ground(a, binding) for a in rule.lhs if a.signature in self._idb)
                rhs = tuple(ground(a, binding) for a in rule.rhs)
                yield Transition(number, lhs, rhs, guards)

    def apply(self, transitions):
        transitions = tuple(transitions)
        for t in transitions:
            validate_atoms(t.lhs)
            validate_atoms(t.rhs)
            validate_atoms(t.guards)
        lhs = Counter(a for t in transitions for a in t.lhs)
        rhs = Counter(a for t in transitions for a in t.rhs)
        guards = {a for t in transitions for a in t.guards}
        if (variables(lhs) or variables(rhs) or variables(guards)
                or any(a.signature in self._idb for a in lhs.keys() | rhs.keys())
                or any(self._state[a] < n for a, n in lhs.items())
                or not guards <= self.derived):
            raise ValueError('invalid or conflicting transition')
        return (self._state - lhs) + rhs


class Evaluator:
    """One latest snapshot and one cache entry per dependency group/component."""
    def __init__(self, rules, clauses):
        self.rules, self.clauses = tuple(rules), tuple(clauses)
        validate_program((), self.rules, self.clauses)
        self.idb = frozenset(validate((), self.rules, self.clauses))
        self.groups = dependency_groups(self.clauses)
        self._base = {}
        self._cache = [None] * len(self.groups)
        self._snapshot = None
        self._source = None

    def evaluate(self, state, *, trusted=False):
        # Only the network may opt into identity checks: its states are replaced,
        # never mutated after publication. Public mutable inputs use equality.
        if not trusted:
            validate_state(state)
        if self._snapshot is not None and ((trusted and state is self._source)
                                           or self._snapshot._state == state):
            self._source = state if trusted else None
            return self._snapshot
        base = defaultdict(set)
        for a, count in state.items():
            if count > 0:
                base[a.signature].add(a)
        validate((a for rows in base.values() for a in rows), (), self.clauses)
        relations = {}
        for h, rows in base.items():
            old = self._base.get(h, EMPTY)
            relations[h] = old if old.rows == rows else Relation(rows)
        self._base = dict(relations)
        for i, group in enumerate(self.groups):
            key = tuple(relations.get(h, EMPTY) for h in group[1])
            old = self._cache[i]
            if old is not None and old[0] == key:
                result = old[1]
            else:
                result = derive_group(group, relations)
                if old is not None:
                    result = {h: old[1][h] if old[1][h].rows == r.rows else r for h, r in result.items()}
                self._cache[i] = (key, result)
            relations.update(result)
        self._snapshot = Snapshot(state, self.rules, self.idb, relations)
        self._source = state if trusted else None
        return self._snapshot
