"""Finite constraint problems, solved and validated by libcat89.

No solving semantics live in this wrapper. Problems are mutable builders;
do not share a problem across concurrent threads.
"""
from dataclasses import dataclass

from ._native import ffi, lib
from .core import check, result, NotSupported


def has_z3():
    return bool(lib.petrell_cat89_has_z3())


def _unsigned(value, ctype="size_t"):
    if type(value) is not int or not 0 <= value < (1 << (8 * ffi.sizeof(ctype))):
        raise ValueError("invalid " + ctype)
    return value


def _array(values):
    return ffi.new("size_t[]", values) if values else ffi.NULL


@dataclass(frozen=True)
class Solution:
    status: str
    assignment: tuple = None


class ConstraintProblem:
    def __init__(self):
        ptr = result("cat89_constraint_problem *", lib.cat89_constraint_new, ffi.NULL)
        self._ptr = ffi.gc(ptr, lib.cat89_constraint_release)

    @property
    def variable_count(self):
        return lib.cat89_constraint_variable_count(self._ptr)

    def variable(self, domain):
        return result("size_t", lib.cat89_constraint_variable,
                      self._ptr, _unsigned(domain))

    def equal(self, a, b):
        check(lib.cat89_constraint_equal(self._ptr, _unsigned(a), _unsigned(b)))

    def unequal(self, a, b):
        check(lib.cat89_constraint_unequal(self._ptr, _unsigned(a), _unsigned(b)))

    def table(self, variables, rows):
        variables = tuple(_unsigned(v) for v in variables)
        rows = tuple(tuple(_unsigned(x) for x in row) for row in rows)
        if any(len(row) != len(variables) for row in rows):
            raise ValueError("constraint row arity mismatch")
        flat = tuple(x for row in rows for x in row)
        check(lib.cat89_constraint_table(self._ptr, len(variables),
                                        _array(variables), len(rows), _array(flat)))

    def validate(self, assignment):
        assignment = tuple(_unsigned(x) for x in assignment)
        return bool(result("int", lib.cat89_constraint_validate, self._ptr,
                           _array(assignment), len(assignment)))

    def solve(self, *, solver="native", work_limit=0, timeout_ms=0):
        """Return SAT with a validated witness, UNSAT, or UNKNOWN.

        A zero limit requests no limit. Operational errors raise; they
        never become UNSAT. The reference solver has no timeout support.
        """
        if solver not in ("native", "z3"):
            raise ValueError("unknown constraint solver")
        if solver == "z3" and not has_z3():
            raise NotSupported("binding built without Z3")
        options = ffi.new("cat89_constraint_options *", {
            "work_limit": _unsigned(work_limit),
            "timeout_ms": _unsigned(timeout_ms, "unsigned"),
        })
        n = self.variable_count
        out = ffi.new("size_t[]", n) if n else ffi.NULL
        status = ffi.new("cat89_constraint_result *")
        check(lib.petrell_cat89_solve(self._ptr, solver == "z3", options,
                                    out, n, status))
        if status[0] == lib.CAT89_CONSTRAINT_SAT:
            return Solution("sat", tuple(ffi.unpack(out, n)) if n else ())
        if status[0] == lib.CAT89_CONSTRAINT_UNSAT:
            return Solution("unsat")
        if status[0] == lib.CAT89_CONSTRAINT_UNKNOWN:
            return Solution("unknown")
        raise RuntimeError("unrecognized native solver status")
