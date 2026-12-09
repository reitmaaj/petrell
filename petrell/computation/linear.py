"""A deliberately small exact, finite integer-linear problem contract.

Payload: variable rows [id, lower, upper, cost], constraint rows
[id, lower, upper], coefficient rows [constraint, variable, coefficient].
All bounds and coefficients are integers. Objective: minimize sum(cost*x).
"""
from dataclasses import dataclass
from .core import ExecutionStatus, Response, Value

OPERATION = "linear.optimize/v1"
REPRESENTATION = "integer-linear/v1"


def _integer(value):
    if type(value) is not int:
        raise ValueError("expected integer")
    return value


def _identifier(value):
    if type(value) is not str or not value:
        raise ValueError("expected nonempty string identifier")
    return value


def _rows(payload, name, arity):
    rows = payload[name]
    if type(rows) is not list:
        raise ValueError("expected row list")
    for row in rows:
        if type(row) is not list or len(row) != arity:
            raise ValueError("invalid row")
        yield row


@dataclass(frozen=True)
class Model:
    variables: tuple
    constraints: tuple
    coefficients: tuple

    @classmethod
    def from_value(cls, value):
        p = value.unpack()
        if type(p) is not dict or set(p) != {"variables", "constraints", "coefficients"}:
            raise ValueError("invalid model fields")
        variables, constraints, coefficients = {}, {}, {}
        for name, lo, hi, cost in _rows(p, "variables", 4):
            name = _identifier(name)
            lo, hi, cost = map(_integer, (lo, hi, cost))
            if name in variables or lo > hi:
                raise ValueError("duplicate variable or inverted bounds")
            variables[name] = (lo, hi, cost)
        if not variables:
            raise ValueError("at least one variable required")
        for name, lo, hi in _rows(p, "constraints", 3):
            name = _identifier(name)
            lo, hi = map(_integer, (lo, hi))
            if name in constraints or lo > hi:
                raise ValueError("duplicate constraint or inverted bounds")
            constraints[name] = (lo, hi)
        for row, col, coef in _rows(p, "coefficients", 3):
            row, col = _identifier(row), _identifier(col)
            if row not in constraints or col not in variables or (row, col) in coefficients:
                raise ValueError("unknown or duplicate coefficient")
            coefficients[row, col] = _integer(coef)
        return cls(tuple((k, *v) for k, v in sorted(variables.items())),
                   tuple((k, *v) for k, v in sorted(constraints.items())),
                   tuple((r, c, v) for (r, c), v in sorted(coefficients.items())))

    def objective(self, assignment):
        if set(assignment) != {name for name, *_ in self.variables}:
            raise ValueError("incomplete or extraneous assignment")
        for name, lo, hi, _ in self.variables:
            x = _integer(assignment[name])
            if not lo <= x <= hi:
                raise ValueError("variable bound violated")
        totals = {name: 0 for name, *_ in self.constraints}
        for row, col, coef in self.coefficients:
            totals[row] += coef * assignment[col]
        for name, lo, hi in self.constraints:
            if not lo <= totals[name] <= hi:
                raise ValueError("constraint violated")
        return sum(cost * assignment[name] for name, _, _, cost in self.variables)

    def response(self, request, status, outcome, assignment=None, evidence=None):
        payload = {}
        if assignment is not None:
            cost = self.objective(assignment)  # independently exact feasibility check
            payload = {"assignments": [[k, assignment[k]] for k in sorted(assignment)],
                       "objective": [[cost]]}
        return Response(request.id, status, outcome, Value.of(payload), Value.of(evidence))

    def rows(self):
        rows = {name: [] for name, *_ in self.constraints}
        for row, col, coef in self.coefficients:
            rows[row].append((col, coef))
        return rows
