"""Typed ordinal DAGs interpreted by libcat89; no expression semantics here."""
from ._native import ffi, lib
from .core import check


def _array(ctype, values):
    return ffi.new(ctype + "[]", values) if values else ffi.NULL


class OrdinalBuffer:
    """Owned C representation of an immutable ordinal sequence."""
    def __init__(self, values):
        values = tuple(values)
        if any(type(x) is not int or x < 0 for x in values):
            raise ValueError("ordinals must be nonnegative integers")
        self.length = len(values)
        self._ptr = _array("size_t", values)


def _buffer(values):
    return values if isinstance(values, OrdinalBuffer) else OrdinalBuffer(values)


OPS = {
    "const": lib.CAT89_EXPR_CONST, "input": lib.CAT89_EXPR_INPUT,
    "lookup": lib.CAT89_EXPR_LOOKUP, "eq": lib.CAT89_EXPR_EQ,
    "not": lib.CAT89_EXPR_NOT, "and": lib.CAT89_EXPR_AND,
    "or": lib.CAT89_EXPR_OR, "if": lib.CAT89_EXPR_IF,
}


class ExpressionProgram:
    """A topological finite-expression DAG with nominal type indices.

    Each node is (op, type, first, count, argument); operands are earlier
    node indices. A table signature is (result type, argument types).
    C validates all descriptors and performs evaluation on each call.
    """
    def __init__(self, domains, bool_type, nodes, operands, column_types,
                 table_signatures):
        self._domains = OrdinalBuffer(domains)
        self._bool = bool_type
        nodes = tuple((OPS[op], t, first, count, arg)
                      for op, t, first, count, arg in nodes)
        self._nodes = _array("cat89_expr_node", nodes)
        self._node_count = len(nodes)
        self._operands = OrdinalBuffer(operands)
        self._columns = tuple(column_types)
        self._tables = tuple((t, OrdinalBuffer(args))
                             for t, args in table_signatures)

    def evaluate(self, columns, tables, rows):
        if type(rows) is not int or rows < 0:
            raise ValueError("invalid row count")
        columns = tuple(_buffer(v) for v in columns)
        tables = tuple(_buffer(v) for v in tables)
        if len(columns) != len(self._columns) or len(tables) != len(self._tables):
            raise ValueError("expression input arity mismatch")
        cs = _array("cat89_expr_column", tuple(
            (t, v._ptr, v.length) for t, v in zip(self._columns, columns)))
        ts = _array("cat89_expr_table", tuple(
            (t, args._ptr, args.length, v._ptr, v.length)
            for (t, args), v in zip(self._tables, tables)))
        out = ffi.new("size_t[]", rows) if rows else ffi.NULL
        check(lib.cat89_finset_expr_eval(
            self._domains._ptr, self._domains.length, self._bool,
            self._nodes, self._node_count, self._operands._ptr,
            self._operands.length, cs, len(columns), ts, len(tables),
            rows, out, ffi.NULL))
        return tuple(ffi.unpack(out, rows)) if rows else ()


def quantify(values, rows, width, *, universal=False):
    """Native existential/universal reduction of a Boolean fibre matrix."""
    if type(rows) is not int or rows < 0 or type(width) is not int or width < 0:
        raise ValueError("invalid quantifier dimensions")
    if type(universal) is not bool:
        raise ValueError("invalid quantifier")
    values = _buffer(values)
    out = ffi.new("size_t[]", rows) if rows else ffi.NULL
    check(lib.cat89_finset_expr_reduce(values._ptr, values.length, rows, width,
                                       universal, out))
    return tuple(ffi.unpack(out, rows)) if rows else ()
