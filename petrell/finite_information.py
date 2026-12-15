"""Independent finite-model checker for Rosetta realizations.

A table declares the entire admissible joint domain of one articulated
context. No inference from a statistical sample is made. Column names
identify information variables; values are strings. Row multiplicity is
irrelevant to deterministic reconstruction.
"""
from itertools import combinations
from dataclasses import dataclass

from .mechanics import MechanicsError, Inconclusive, strings


@dataclass(frozen=True)
class Counterexample:
    first: tuple
    second: tuple


class FiniteModel:
    def __init__(self, columns, rows):
        self.columns = strings(columns, "model columns")
        if not self.columns:
            raise MechanicsError("empty model columns")
        if not isinstance(rows, (list, tuple)) or not rows:
            raise MechanicsError("finite model requires a nonempty complete domain")
        validated = []
        for row in rows:
            if (not isinstance(row, (list, tuple)) or len(row) != len(self.columns)
                    or any(not isinstance(value, str) for value in row)):
                raise MechanicsError("invalid finite model row")
            validated.append(tuple(row))
        self.rows = tuple(sorted(set(validated)))
        self._indices = {name: i for i, name in enumerate(self.columns)}

    def grouping(self, names):
        names = strings(names, "model grouping")
        if not set(names) <= self._indices.keys():
            raise MechanicsError("unknown model column")
        return tuple(sorted(names))

    def _project(self, row, names):
        return tuple(row[self._indices[n]] for n in names)

    def check(self, source, target):
        """Return None on exact functional determination, otherwise a witness."""
        source, target = self.grouping(source), self.grouping(target)
        observed = {}
        for row in self.rows:
            key = self._project(row, source)
            prior = observed.setdefault(key, row)
            if self._project(prior, target) != self._project(row, target):
                return Counterexample(prior, row)
        return None

    def equivalent(self, left, right):
        """Both directional determinations; return a counterexample if either fails."""
        return self.check(left, right) or self.check(right, left)

    def realization(self, inputs, outputs):
        """Construct an executable partial map on exactly the modeled input domain.

        Missing input tuples lie outside the declared domain. In particular,
        no arbitrary representative is chosen for a nondeterministic mapping.
        """
        inputs, outputs = strings(inputs, "inputs"), strings(outputs, "outputs")
        self.grouping(inputs)
        self.grouping(outputs)
        if self.check(inputs, outputs) is not None:
            raise MechanicsError("realization is not functional on the finite domain")
        return {self._project(row, inputs): self._project(row, outputs)
                for row in self.rows}

    def minimal_determinants(self, target, candidates, *, max_subsets=10000):
        """All inclusion-minimal determinants within the supplied column pool.

        Exhaustion raises Inconclusive rather than returning an incomplete set.
        """
        target, candidates = self.grouping(target), self.grouping(candidates)
        if type(max_subsets) is not int or max_subsets <= 0:
            raise MechanicsError("max_subsets must be positive")
        result = []
        tested = 0
        for size in range(len(candidates) + 1):
            for subset in combinations(candidates, size):
                if tested == max_subsets:
                    raise Inconclusive("finite discovery subset budget exhausted")
                tested += 1
                group = frozenset(subset)
                if any(old <= group for old in result):
                    continue
                if self.check(subset, target) is None:
                    result.append(group)
        return tuple(result)
