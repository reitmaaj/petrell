"""Thin binding of simultaneous updates to finite-function families."""
from ._native import ffi, lib
from .core import FinSet, Morphism, NativeError, check


class DuplicateWrite(NativeError):
    """Two assignments target the same finite-function cell."""


def apply_transition(category, fields, writes):
    """Return a family of immutable maps after atomic native updates.

    All write indices and values refer to the pre-state's finite ordinals.
    No ordering or conflict resolution policy is implemented in Python.
    """
    if not isinstance(category, FinSet):
        raise TypeError("expected FinSet")
    fields = tuple(fields)
    pointers = tuple(category._require(f, Morphism) for f in fields)
    writes = tuple(tuple(w) for w in writes)
    for row in writes:
        if len(row) != 3 or any(type(x) is not int or x < 0 for x in row):
            raise ValueError("invalid point assignment")
    n = len(fields)
    before = ffi.new("cat89_mor *[]", pointers) if n else ffi.NULL
    after = ffi.new("cat89_mor *[]", n) if n else ffi.NULL
    changes = ffi.new("cat89_finset_write[]", writes) if writes else ffi.NULL
    status = lib.cat89_finset_transition_apply(category._ptr, before, n,
                                               changes, len(writes),
                                               ffi.NULL, after)
    if status == lib.CAT89_NOT_FOUND:
        raise DuplicateWrite("multiple writes to one cell")
    check(status)
    result = []
    try:
        for i in range(n):
            owned = category._morphism(after[i])
            after[i] = ffi.NULL
            result.append(owned)
        return tuple(result)
    finally:
        # Handles not yet transferred to Python retain native ownership.
        for i in range(n):
            lib.cat89_mor_release(category._ptr, after[i])
