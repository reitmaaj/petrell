"""Native handles are owned by their wrappers; no raw pointer crosses games."""
from functools import cached_property

from ._native import ffi, lib


class NativeError(RuntimeError):
    pass


class DomainError(NativeError):
    pass


class NotSupported(NativeError):
    pass


class BudgetExhausted(NativeError):
    pass


def check(status):
    if status == lib.CAT89_OK:
        return
    cls = {lib.CAT89_INVALID: ValueError, lib.CAT89_DOMAIN: DomainError,
           lib.CAT89_NOT_SUPPORTED: NotSupported,
           lib.CAT89_NOMEM: MemoryError}.get(status, NativeError)
    raise cls(ffi.string(lib.cat89_status_name(status)).decode("ascii"))


def result(ctype, operation, *args):
    out = ffi.new(ctype + " *")
    check(operation(*args, out))
    return out[0]


class Object:
    def __init__(self, category, ptr):
        self.category = category
        self._ptr = ptr

    @cached_property
    def cardinality(self):
        if not isinstance(self.category, FinSet):
            raise NotSupported("not a finite ordinal")
        return result("size_t", lib.cat89_finset_cardinality,
                      self.category._ptr, self._ptr)

    def same(self, other):
        return (isinstance(other, Object) and self.category is other.category
                and bool(lib.cat89_obj_same(self.category._ptr, self._ptr,
                                            other._ptr)))


class Morphism:
    def __init__(self, category, ptr):
        self.category = category
        # The closure retains the category even if this wrapper is collected.
        self._ptr = ffi.gc(ptr, lambda p: lib.cat89_mor_release(category._ptr, p))

    @cached_property
    def dom(self):
        return self.category._object(result("const cat89_obj *", lib.cat89_dom,
                                            self.category._ptr, self._ptr))

    @cached_property
    def cod(self):
        return self.category._object(result("const cat89_obj *", lib.cat89_cod,
                                            self.category._ptr, self._ptr))

    def __matmul__(self, other):
        return self.category.compose(self, other)

    def equal(self, other):
        self.category._require(other, Morphism)
        if self.category._eq is None:
            raise NotSupported("no decidable equality capability")
        return bool(result("int", lib.cat89_mor_equal, self.category._eq,
                           self._ptr, other._ptr))

    def __call__(self, index):
        if not isinstance(self.category, FinSet):
            raise NotSupported("not a finite function")
        if type(index) is not int or index < 0:
            raise ValueError("invalid index")
        return result("size_t", lib.cat89_finset_apply,
                      self.category._ptr, self._ptr, index)

    @cached_property
    def _values(self):
        if not isinstance(self.category, FinSet):
            raise NotSupported("not a finite function")
        n = self.dom.cardinality
        arr = ffi.new("size_t[]", n) if n else ffi.NULL
        check(lib.cat89_finset_copy(self.category._ptr, self._ptr, arr, n))
        return tuple(ffi.unpack(arr, n)) if n else ()

    def values(self):
        return self._values


class Category:
    def __init__(self, ptr, eq=ffi.NULL):
        self._ptr = ffi.gc(ptr, lib.cat89_category_release)
        self._eq = None if eq == ffi.NULL else ffi.gc(eq, lib.cat89_eq_release)

    def _require(self, value, cls):
        if not isinstance(value, cls) or value.category is not self:
            raise ValueError("foreign categorical handle")
        return value._ptr

    def _object(self, ptr):
        return Object(self, ptr)

    def _morphism(self, ptr):
        return Morphism(self, ptr)

    def identity(self, obj):
        return self._morphism(result("cat89_mor *", lib.cat89_identity,
                                     self._ptr, self._require(obj, Object)))

    def compose(self, g, f):
        return self._morphism(result("cat89_mor *", lib.cat89_compose,
                                     self._ptr, self._require(g, Morphism),
                                     self._require(f, Morphism)))

    def fixed_point(self, seed, step, budget):
        if self._eq is None:
            raise NotSupported("no decidable equality capability")
        if type(budget) is not int or budget < 0:
            raise ValueError("invalid fixed point budget")
        seed_ptr = self._require(seed, Morphism)
        errors = []

        @ffi.callback("cat89_fixpoint_step", error=lib.CAT89_CALLBACK)
        def callback(ctx, current, out):
            out[0] = ffi.NULL
            try:
                check(lib.cat89_mor_retain(self._ptr, current))
                owned = self._morphism(current)
                following = step(owned)
                ptr = self._require(following, Morphism)
                check(lib.cat89_mor_retain(self._ptr, ptr))
                out[0] = ptr
                return lib.CAT89_OK
            except BaseException as exc:
                errors.append(exc)
                return lib.CAT89_CALLBACK

        out = ffi.new("cat89_mor **")
        steps = ffi.new("size_t *")
        status = lib.cat89_fixpoint_iterate(self._ptr, self._eq, seed_ptr,
                                           callback, ffi.NULL, budget, out, steps)
        if errors:
            raise errors[0]
        if status == lib.CAT89_NOT_FOUND:
            raise BudgetExhausted("fixed point did not stabilize within budget")
        check(status)
        return self._morphism(out[0]), int(steps[0])


class FinSet(Category):
    def __init__(self):
        ptr, eq = ffi.new("cat89_category **"), ffi.new("cat89_eq **")
        check(lib.cat89_finset_category_new(ffi.NULL, ptr, eq))
        super().__init__(ptr[0], eq[0])

    def ordinal(self, n):
        if type(n) is not int or n < 0:
            raise ValueError("invalid cardinality")
        return self._object(result("const cat89_obj *", lib.cat89_finset_obj,
                                   self._ptr, n))

    def function(self, dom, cod, values):
        a, b = self._require(dom, Object), self._require(cod, Object)
        values = tuple(values)
        n, m = dom.cardinality, cod.cardinality
        if len(values) != n or any(
                type(x) is not int or not 0 <= x < m for x in values):
            raise ValueError("invalid total function")
        arr = ffi.new("size_t[]", values) if values else ffi.NULL
        return self._morphism(result("cat89_mor *", lib.cat89_finset_mor,
                                     self._ptr, a, b, arr, len(values)))

    @cached_property
    def _pullback(self):
        return ffi.gc(result("cat89_pullback *", lib.cat89_finset_pullback_new,
                             self._ptr, ffi.NULL), lib.cat89_pullback_release)

    def pullback(self, f, g):
        a, b = self._require(f, Morphism), self._require(g, Morphism)
        cap = self._pullback
        out = ffi.new("cat89_limit **")
        points = [ffi.new("const cat89_obj **") for _ in range(3)]
        check(lib.cat89_pullback_make(cap, a, b, out, *points))
        return Pullback(self, out[0], tuple(p[0] for p in points))

    def reachability(self, family, source, target):
        return FamilyReachability(self, family, source, target)

    def logic(self):
        return PredicateDoctrine(self)

    def cartesian(self):
        return Cartesian(self)


class FamilyReachability:
    """Native reverse shortest ranks for an implicit family-product span."""
    def __init__(self, category, family, source, target):
        self.category = category
        f = category._require(family, Object)
        s, t = (category._require(m, Morphism) for m in (source, target))
        self.length = family.cardinality * source.cod.cardinality
        self._ptr = ffi.gc(result("cat89_finset_reachability *",
                                  lib.cat89_finset_reachability_new_family,
                                  category._ptr, f, s, t, ffi.NULL),
                           lib.cat89_finset_reachability_release)

    def distances(self, seed, enabled):
        s, e = (self.category._require(m, Morphism) for m in (seed, enabled))
        n = self.length
        buf = ffi.new("size_t[]", n) if n else ffi.NULL
        check(lib.cat89_finset_reachability_update(self._ptr, s, e, buf, n))
        infinity = int(ffi.cast("size_t", -1))
        return tuple(None if d == infinity else d for d in ffi.unpack(buf, n)) if n else ()


class Pullback:
    def __init__(self, category, ptr, points):
        self.category = category
        self._ptr = ffi.gc(ptr, lib.cat89_limit_release)
        self._points = points

    @property
    def apex(self):
        return self.category._object(lib.cat89_cone_apex(
            lib.cat89_limit_cone(self._ptr)))

    def leg(self, index):
        return self.category._morphism(result("cat89_mor *", lib.cat89_cone_leg,
                                              lib.cat89_limit_cone(self._ptr),
                                              self._points[index]))


class PredicateDoctrine:
    def __init__(self, category):
        self.category = category
        self._ptr = ffi.gc(result("cat89_predicate_doctrine *",
                                  lib.cat89_finset_predicate_new,
                                  category._ptr, ffi.NULL),
                           lib.cat89_predicate_release)

    @property
    def truth(self):
        return self.category._object(lib.cat89_predicate_truth(self._ptr))

    def characteristic(self, values):
        values = tuple(values)
        if any(type(x) is not bool for x in values):
            raise ValueError("expected Boolean values")
        return self.category.function(self.category.ordinal(len(values)),
                                      self.truth, tuple(map(int, values)))

    def _apply(self, name, *args):
        return self.category._morphism(result("cat89_mor *",
            getattr(lib, "cat89_predicate_" + name), self._ptr, *args))

    def top(self, obj):
        return self._apply("top", self.category._require(obj, Object))

    def bottom(self, obj):
        return self._apply("bottom", self.category._require(obj, Object))

    def _mors(self, name, *args):
        return self._apply(name, *(self.category._require(x, Morphism) for x in args))

    def negate(self, p):
        return self._mors("not", p)

    def meet(self, p, q):
        return self._mors("meet", p, q)

    def join(self, p, q):
        return self._mors("join", p, q)

    def reindex(self, f, p):
        return self._mors("reindex", f, p)

    def exists(self, f, p):
        return self._mors("exists", f, p)

    def forall(self, f, p):
        return self._mors("forall", f, p)

    def leq(self, p, q):
        return bool(result("int", lib.cat89_predicate_leq, self._ptr,
                           self.category._eq, self.category._require(p, Morphism),
                           self.category._require(q, Morphism)))


class Cartesian:
    def __init__(self, category):
        self.category = category
        self._ptr = ffi.gc(result("cat89_symmetric *",
                                  lib.cat89_finset_cartesian_new,
                                  category._ptr, ffi.NULL),
                           lib.cat89_symmetric_release)

    def tensor(self, a, b):
        c = self.category
        if isinstance(a, Object):
            return c._object(result("const cat89_obj *", lib.cat89_monoidal_tensor_obj,
                lib.cat89_symmetric_monoidal(self._ptr), c._require(a, Object),
                c._require(b, Object)))
        return c._morphism(result("cat89_mor *", lib.cat89_monoidal_tensor_mor,
            lib.cat89_symmetric_monoidal(self._ptr), c._require(a, Morphism),
            c._require(b, Morphism)))

    def swap(self, a, b):
        c = self.category
        return c._morphism(result("cat89_mor *", lib.cat89_symmetric_swap,
                                 self._ptr, c._require(a, Object),
                                 c._require(b, Object)))


class SpanCategory(Category):
    def __init__(self, base):
        if not isinstance(base, FinSet):
            raise ValueError("span base must be FinSet")
        ptr, eq = ffi.new("cat89_category **"), ffi.new("cat89_eq **")
        check(lib.cat89_span_category_new(base._ptr, ffi.NULL, ptr, eq))
        super().__init__(ptr[0], eq[0])
        self.base = base

    def span(self, left, right):
        return self._morphism(result("cat89_mor *", lib.cat89_span_mor_new,
            self._ptr, self.base._require(left, Morphism),
            self.base._require(right, Morphism)))

    def multiplicity(self, span, a, b):
        return result("unsigned long", lib.cat89_span_multiplicity, self._ptr,
                      self._require(span, Morphism), a, b)


class FreeCategory(Category):
    """Lazy path category. Python owns the stable vertex and edge tokens.

    Do not share a mutable backend instance between concurrent threads.
    """
    def __init__(self):
        vertices = {}
        edges = {}
        same = ffi.callback("int(void *, const void *, const void *)",
                            lambda ctx, a, b: int(a == b), error=0)
        source = ffi.callback("const void *(void *, const void *)",
                              lambda ctx, e: ffi.cast("void **", e)[0],
                              error=ffi.NULL)
        target = ffi.callback("const void *(void *, const void *)",
                              lambda ctx, e: ffi.cast("void **", e)[1],
                              error=ffi.NULL)
        vertex_hash = ffi.callback("cat89_free_vertex_hash",
                                   lambda ctx, v: ffi.cast("size_t *", v)[0],
                                   error=0)
        ops = ffi.new("cat89_free_graph_ops *", [same, source, target])
        ptr = result("cat89_category *", lib.cat89_free_category_new_indexed,
                     ops, vertex_hash, ffi.NULL, ffi.NULL)
        super().__init__(ptr)
        self._vertices = vertices
        self._edges = edges
        # Keep callbacks and tokens alive through the native category's life.
        self._callbacks = (same, source, target, vertex_hash, ops)

    def graph_size(self):
        """Counts of retained semantic vertices and generating edge tokens."""
        return {"vertices": len(self._vertices), "edges": len(self._edges)}

    def _token(self, label):
        if label not in self._vertices:
            self._vertices[label] = ffi.new("size_t *", len(self._vertices))
        return self._vertices[label]

    def vertex(self, label):
        return self._object(result("const cat89_obj *", lib.cat89_free_obj,
                                   self._ptr, self._token(label)))

    def edge(self, source, target, *, key=None):
        src, dst = self._token(source), self._token(target)
        identity = (src[0], dst[0], object() if key is None else key)
        if identity not in self._edges:
            self._edges[identity] = ffi.new("void *[2]", [src, dst])
        return self._morphism(result("cat89_mor *", lib.cat89_free_edge,
                                     self._ptr, self._edges[identity]))
