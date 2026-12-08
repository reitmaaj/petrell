"""Finite ordinal binding and streaming equality joins implemented in C."""
from ._native import ffi, lib
from .core import check, BudgetExhausted, result
from .expression import OrdinalBuffer


def _output(n):
    return ffi.new("size_t[]", n) if n else ffi.NULL


def _unpack(pointer, n):
    return tuple(ffi.unpack(pointer, n)) if n else ()


def _matrix(rows, width):
    if type(width) is not int or width < 0:
        raise ValueError("invalid width")
    rows = tuple(tuple(row) for row in rows)
    if any(len(row) != width for row in rows):
        raise ValueError("invalid matrix width")
    return OrdinalBuffer(x for row in rows for x in row), len(rows)


def _mask(flags, n):
    if flags is None:
        return OrdinalBuffer(())
    flags = tuple(flags)
    if len(flags) != n or any(v not in (False, True) for v in flags):
        raise ValueError("invalid mask")
    return OrdinalBuffer(int(v) for v in flags)


def parameter_rows(domains, fixed, limit):
    domains = OrdinalBuffer(domains)
    width = domains.length
    fixed = tuple(fixed)
    if len(fixed) != width or type(limit) is not int or limit < 0:
        raise ValueError("invalid binding request")
    mask = _mask((v is not None for v in fixed), width)
    values = OrdinalBuffer(0 if v is None else v for v in fixed)
    args = (domains._ptr, width, mask._ptr, values._ptr, limit)
    count = ffi.new("size_t *")
    status = lib.cat89_query_rows(*args, ffi.NULL, 0, count)
    if status == lib.CAT89_NOT_FOUND:
        raise BudgetExhausted("parameter space exceeds row budget")
    check(status)
    n = count[0]
    cells = n * width
    out = _output(cells)
    if cells:
        check(lib.cat89_query_rows(*args, out, cells, count))
    return tuple(tuple(out[i*width+j] for j in range(width)) for i in range(n))


class GuardOrder:
    def __init__(self, domains, masks):
        self.domains = OrdinalBuffer(domains)
        width = self.domains.length
        masks = tuple(tuple(int(v) for v in mask) for mask in masks)
        self.masks, self.terms = _matrix(masks, width)

    def choose(self, remaining, bound):
        rem = _mask(remaining, self.terms)
        seen = _mask(bound, self.domains.length)
        out = ffi.new("size_t *")
        status = lib.cat89_query_choose(self.domains._ptr, self.domains.length,
                                        self.masks._ptr, self.terms,
                                        rem._ptr, seen._ptr, out)
        if status == lib.CAT89_NOT_FOUND:
            return None
        check(status)
        return out[0]


def distinct(rows, width):
    matrix, n = _matrix(rows, width)
    reps, owners = _output(n), _output(n)
    count = ffi.new("size_t *")
    check(lib.cat89_query_distinct(matrix._ptr, n, width, ffi.NULL,
                                   reps, owners, count))
    return _unpack(reps, count[0]), _unpack(owners, n)


class EqualityIndex:
    def __init__(self, keys, width, enabled=None):
        matrix, n = _matrix(keys, width)
        self.width = width
        self.rows = n
        mask = _mask(enabled, n)
        ptr = result("cat89_query_index *", lib.cat89_query_index_new,
                     matrix._ptr, n, width, mask._ptr, ffi.NULL)
        self._ptr = ffi.gc(ptr, lib.cat89_query_index_release)

    def probe(self, keys, enabled=None):
        matrix, n = _matrix(keys, self.width)
        mask = _mask(enabled, n)
        heads = _output(n)
        check(lib.cat89_query_probe(self._ptr, matrix._ptr, n, mask._ptr, heads))
        return JoinProbe(self, heads, n)


class JoinProbe:
    def __init__(self, index, heads, count):
        self.index = index
        self._heads = heads
        self.count = count

    def exists(self):
        return tuple(int(h != self.index.rows)
                     for h in _unpack(self._heads, self.count))

    def batches(self, limit):
        if type(limit) is not int or limit <= 0:
            raise ValueError("invalid batch limit")
        if not self.count:
            return
        # Avoid allocating the full budget for tiny joins.
        limit = min(limit, max(1, self.count * self.index.rows))
        owners, witnesses = _output(limit), _output(limit)
        row, next_witness, count = (ffi.new("size_t *") for _ in range(3))
        while row[0] < self.count:
            check(lib.cat89_query_pairs(self.index._ptr, self._heads, self.count,
                                        row, next_witness, limit, owners,
                                        witnesses, count))
            if count[0]:
                yield _unpack(owners, count[0]), _unpack(witnesses, count[0])
