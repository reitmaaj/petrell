"""Native sparse minimum-cost flows; no Python solver implementation."""
from dataclasses import dataclass
from math import isfinite

from ._native import ffi, lib
from .core import check, result, NotSupported
from .constraint import _unsigned


def has_highs():
    return bool(lib.petrell_cat89_has_highs())


@dataclass(frozen=True)
class FlowArc:
    tail: int
    head: int
    capacity: float
    cost: float
    lower: float = 0.0
    integral: bool = False


@dataclass(frozen=True)
class FlowSolution:
    status: str
    flow: tuple = None
    objective: float = None


class NetworkFlow:
    def __init__(self, balances, arcs):
        balances = tuple(float(v) for v in balances)
        arcs = tuple(arcs)
        if not all(isfinite(v) for v in balances):
            raise ValueError("nonfinite balance")
        rows = []
        for a in arcs:
            if not isinstance(a, FlowArc) or type(a.integral) is not bool:
                raise ValueError("expected FlowArc")
            tail, head = _unsigned(a.tail), _unsigned(a.head)
            if tail >= len(balances) or head >= len(balances):
                raise ValueError("unknown node")
            if not all(isfinite(v) for v in (a.lower, a.capacity, a.cost)):
                raise ValueError("nonfinite arc parameter")
            rows.append(dict(tail=tail, head=head,
                             flow=dict(bounds=dict(has_lower=1, has_upper=1,
                                                   lower=a.lower, upper=a.capacity),
                                       cost=a.cost, integral=int(a.integral))))
        b = ffi.new("double[]", balances) if balances else ffi.NULL
        a = ffi.new("cat89_networkopt_arc[]", rows) if rows else ffi.NULL
        ptr = result("cat89_opt_problem *", lib.cat89_networkopt_model,
                     len(balances), b, len(rows), a, ffi.NULL)
        self._ptr = ffi.gc(ptr, lib.cat89_opt_release)
        self._size = len(rows)

    def solve(self, *, timeout_ms=0, tolerance=1e-6, relative_gap=0.0):
        if not has_highs():
            raise NotSupported("binding built without HiGHS")
        options = ffi.new("cat89_opt_options *", dict(
            tolerance=tolerance, relative_gap=relative_gap,
            time_limit_ms=_unsigned(timeout_ms, "unsigned")))
        x = ffi.new("double[]", self._size) if self._size else ffi.NULL
        status = ffi.new("cat89_opt_result *")
        objective = ffi.new("double *")
        check(lib.petrell_cat89_optimize(self._ptr, options, x, self._size,
                                        status, objective))
        name = {lib.CAT89_OPT_UNKNOWN: "unknown", lib.CAT89_OPT_OPTIMAL: "optimal",
                lib.CAT89_OPT_FEASIBLE: "feasible",
                lib.CAT89_OPT_INFEASIBLE: "infeasible",
                lib.CAT89_OPT_UNBOUNDED: "unbounded",
                lib.CAT89_OPT_INFEASIBLE_OR_UNBOUNDED: "infeasible_or_unbounded"}[status[0]]
        if name in ("optimal", "feasible"):
            return FlowSolution(name, tuple(ffi.unpack(x, self._size))
                                if self._size else (), objective[0])
        return FlowSolution(name)
