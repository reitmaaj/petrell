"""Build the native library separately from the generated CFFI C code."""
import atexit
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

from cffi import FFI

REVISION = "5c7fe82ea6e76f6cdbc5c12b3490fde6be930cf6"
root = Path(os.environ.get("CAT89_SOURCE", "../libcat89")).expanduser().resolve()
optimization = os.environ.get("CAT89_OPT", "-O2")
if optimization not in ("-O0", "-O1", "-O2", "-O3"):
    raise ValueError("CAT89_OPT must be -O0, -O1, -O2 or -O3")


with_z3 = os.environ.get("CAT89_WITH_Z3", "0")
if with_z3 not in ("0", "1"):
    raise ValueError("CAT89_WITH_Z3 must be 0 or 1")
with_z3 = with_z3 == "1"
with_highs = os.environ.get("CAT89_WITH_HIGHS", "0")
if with_highs not in ("0", "1"):
    raise ValueError("CAT89_WITH_HIGHS must be 0 or 1")
with_highs = with_highs == "1"
extensions = ["free", "finset", "span", "reachability", "fixpoint", "solver_native",
              "finset_transition", "finset_expr", "networkopt"]
if with_highs:
    extensions.append("solver_highs")
highs_cflags = shlex.split(os.environ.get("HIGHS_CFLAGS", "-isystem /usr/include/highs"))
highs_libs = shlex.split(os.environ.get("HIGHS_LIBS", "-lhighs")) if with_highs else []
if with_z3:
    extensions.append("solver_z3")
z3_cflags = shlex.split(os.environ.get("Z3_CFLAGS", ""))
z3_libs = shlex.split(os.environ.get("Z3_LIBS", "-lz3")) if with_z3 else []


def native_archive():
    if not (root / "include/cat89.h").is_file():
        raise RuntimeError("Set CAT89_SOURCE to the pinned libcat89 checkout")
    revision = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    changes = subprocess.check_output(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
        text=True)
    if revision != REVISION or changes:
        raise RuntimeError("libcat89 must match clean pinned revision " + REVISION)
    build = Path(tempfile.mkdtemp(prefix="cat89-"))
    atexit.register(shutil.rmtree, build, ignore_errors=True)
    cc = shlex.split(os.environ.get("CC", "cc"))
    ar = shlex.split(os.environ.get("AR", "ar"))
    objects = []
    # Let libcat89 determine the dependency closure; never guess its layout.
    sources = subprocess.check_output(
        ["sh", "scripts/source-files", "selected", *extensions],
        cwd=root, text=True).splitlines()
    if not sources or len(set(sources)) != len(sources):
        raise RuntimeError("invalid libcat89 source list")
    for index, name in enumerate(sources):
        source = root / name
        target = build / (str(index) + "-" + source.stem + ".o")
        extra = (z3_cflags if name.startswith("extensions/solver_z3/") else
                 highs_cflags if name.startswith("extensions/solver_highs/") else [])
        subprocess.run(cc + ["-std=c89", "-pedantic-errors", "-Wall", "-Wextra",
                             "-Werror", optimization, "-fPIC", "-I" + str(root / "include"),
                             "-I" + str(root / "src")] + extra +
                       ["-c", str(source), "-o", str(target)], check=True)
        objects.append(str(target))
    archive = build / "libcat89.a"
    subprocess.run(ar + ["rcs", str(archive)] + objects, check=True)
    return archive


ffibuilder = FFI()
ffibuilder.cdef("""
typedef enum cat89_status {
    CAT89_OK = 0, CAT89_NOT_FOUND = 1, CAT89_INVALID = -1,
    CAT89_DOMAIN = -2, CAT89_NOT_SUPPORTED = -3, CAT89_NOMEM = -4,
    CAT89_CALLBACK = -5
} cat89_status;
typedef struct cat89_allocator cat89_allocator;
typedef struct cat89_category cat89_category;
typedef struct cat89_obj cat89_obj;
typedef struct cat89_mor cat89_mor;
typedef struct cat89_eq cat89_eq;
typedef struct cat89_pullback cat89_pullback;
typedef struct cat89_limit cat89_limit;
typedef struct cat89_cone cat89_cone;
typedef struct cat89_monoidal cat89_monoidal;
typedef struct cat89_symmetric cat89_symmetric;
typedef struct cat89_predicate_doctrine cat89_predicate_doctrine;
typedef struct cat89_finset_reachability cat89_finset_reachability;

const char *cat89_status_name(cat89_status);
void cat89_category_release(cat89_category *);
void cat89_eq_release(cat89_eq *);
cat89_status cat89_mor_retain(const cat89_category *, cat89_mor *);
void cat89_mor_release(const cat89_category *, cat89_mor *);
cat89_status cat89_dom(const cat89_category *, const cat89_mor *, const cat89_obj **);
cat89_status cat89_cod(const cat89_category *, const cat89_mor *, const cat89_obj **);
cat89_status cat89_identity(const cat89_category *, const cat89_obj *, cat89_mor **);
cat89_status cat89_compose(const cat89_category *, const cat89_mor *, const cat89_mor *, cat89_mor **);
int cat89_obj_same(const cat89_category *, const cat89_obj *, const cat89_obj *);
cat89_status cat89_mor_equal(const cat89_eq *, const cat89_mor *, const cat89_mor *, int *);
cat89_status cat89_finset_category_new(const cat89_allocator *, cat89_category **, cat89_eq **);
cat89_status cat89_finset_obj(cat89_category *, size_t, const cat89_obj **);
cat89_status cat89_finset_mor(cat89_category *, const cat89_obj *, const cat89_obj *, const size_t *, size_t, cat89_mor **);
cat89_status cat89_finset_cardinality(const cat89_category *, const cat89_obj *, size_t *);
cat89_status cat89_finset_apply(const cat89_category *, const cat89_mor *, size_t, size_t *);
cat89_status cat89_finset_copy(const cat89_category *, const cat89_mor *, size_t *, size_t);
cat89_status cat89_finset_reachability_new_family(cat89_category *, const cat89_obj *, const cat89_mor *, const cat89_mor *, const cat89_allocator *, cat89_finset_reachability **);
void cat89_finset_reachability_release(cat89_finset_reachability *);
cat89_status cat89_finset_reachability_update(cat89_finset_reachability *, const cat89_mor *, const cat89_mor *, size_t *, size_t);

typedef struct cat89_free_graph_ops {
    int (*vertex_same)(void *, const void *, const void *);
    const void *(*edge_source)(void *, const void *);
    const void *(*edge_target)(void *, const void *);
} cat89_free_graph_ops;
cat89_status cat89_free_category_new(const cat89_free_graph_ops *, void *, const cat89_allocator *, cat89_category **);
typedef size_t (*cat89_free_vertex_hash)(void *, const void *);
cat89_status cat89_free_category_new_indexed(const cat89_free_graph_ops *, cat89_free_vertex_hash, void *, const cat89_allocator *, cat89_category **);
cat89_status cat89_free_obj(cat89_category *, const void *, const cat89_obj **);
cat89_status cat89_free_edge(cat89_category *, const void *, cat89_mor **);

cat89_status cat89_finset_pullback_new(cat89_category *, const cat89_allocator *, cat89_pullback **);
void cat89_pullback_release(cat89_pullback *);
cat89_status cat89_pullback_make(const cat89_pullback *, cat89_mor *, cat89_mor *, cat89_limit **, const cat89_obj **, const cat89_obj **, const cat89_obj **);
void cat89_limit_release(cat89_limit *);
cat89_cone *cat89_limit_cone(const cat89_limit *);
const cat89_obj *cat89_cone_apex(const cat89_cone *);
cat89_status cat89_cone_leg(const cat89_cone *, const cat89_obj *, cat89_mor **);

cat89_status cat89_finset_predicate_new(cat89_category *, const cat89_allocator *, cat89_predicate_doctrine **);
void cat89_predicate_release(cat89_predicate_doctrine *);
const cat89_obj *cat89_predicate_truth(const cat89_predicate_doctrine *);
cat89_status cat89_predicate_top(const cat89_predicate_doctrine *, const cat89_obj *, cat89_mor **);
cat89_status cat89_predicate_bottom(const cat89_predicate_doctrine *, const cat89_obj *, cat89_mor **);
cat89_status cat89_predicate_not(const cat89_predicate_doctrine *, cat89_mor *, cat89_mor **);
cat89_status cat89_predicate_meet(const cat89_predicate_doctrine *, cat89_mor *, cat89_mor *, cat89_mor **);
cat89_status cat89_predicate_join(const cat89_predicate_doctrine *, cat89_mor *, cat89_mor *, cat89_mor **);
cat89_status cat89_predicate_leq(const cat89_predicate_doctrine *, const cat89_eq *, cat89_mor *, cat89_mor *, int *);
cat89_status cat89_predicate_reindex(const cat89_predicate_doctrine *, cat89_mor *, cat89_mor *, cat89_mor **);
cat89_status cat89_predicate_exists(const cat89_predicate_doctrine *, cat89_mor *, cat89_mor *, cat89_mor **);
cat89_status cat89_predicate_forall(const cat89_predicate_doctrine *, cat89_mor *, cat89_mor *, cat89_mor **);

cat89_status cat89_finset_cartesian_new(cat89_category *, const cat89_allocator *, cat89_symmetric **);
void cat89_symmetric_release(cat89_symmetric *);
cat89_monoidal *cat89_symmetric_monoidal(const cat89_symmetric *);
cat89_status cat89_monoidal_tensor_obj(const cat89_monoidal *, const cat89_obj *, const cat89_obj *, const cat89_obj **);
cat89_status cat89_monoidal_tensor_mor(const cat89_monoidal *, cat89_mor *, cat89_mor *, cat89_mor **);
cat89_status cat89_symmetric_swap(const cat89_symmetric *, const cat89_obj *, const cat89_obj *, cat89_mor **);

cat89_status cat89_span_category_new(cat89_category *, const cat89_allocator *, cat89_category **, cat89_eq **);
cat89_status cat89_span_mor_new(cat89_category *, const cat89_mor *, const cat89_mor *, cat89_mor **);
cat89_status cat89_span_multiplicity(const cat89_category *, const cat89_mor *, size_t, size_t, unsigned long *);

typedef cat89_status (*cat89_fixpoint_step)(void *, cat89_mor *, cat89_mor **);
cat89_status cat89_fixpoint_iterate(cat89_category *, const cat89_eq *, cat89_mor *, cat89_fixpoint_step, void *, size_t, cat89_mor **, size_t *);
typedef struct cat89_expr_column {
    size_t type;
    const size_t *values;
    size_t length;
} cat89_expr_column;
typedef struct cat89_expr_table {
    size_t type;
    const size_t *args;
    size_t arity;
    const size_t *values;
    size_t length;
} cat89_expr_table;
typedef enum cat89_expr_op {
    CAT89_EXPR_CONST = 0, CAT89_EXPR_INPUT, CAT89_EXPR_LOOKUP,
    CAT89_EXPR_EQ, CAT89_EXPR_NOT, CAT89_EXPR_AND, CAT89_EXPR_OR, CAT89_EXPR_IF
} cat89_expr_op;
typedef struct cat89_expr_node {
    cat89_expr_op op;
    size_t type;
    size_t first;
    size_t count;
    size_t argument;
} cat89_expr_node;
cat89_status cat89_finset_expr_eval(
    const size_t *, size_t, size_t, const cat89_expr_node *, size_t,
    const size_t *, size_t, const cat89_expr_column *, size_t,
    const cat89_expr_table *, size_t, size_t, size_t *, const cat89_allocator *);
cat89_status cat89_finset_expr_reduce(const size_t *, size_t, size_t, size_t, int, size_t *);
typedef struct cat89_finset_write {
    size_t field;
    size_t cell;
    size_t value;
} cat89_finset_write;
cat89_status cat89_finset_transition_apply(cat89_category *, cat89_mor *const *,
    size_t, const cat89_finset_write *, size_t, const cat89_allocator *, cat89_mor **);
typedef struct cat89_constraint_problem cat89_constraint_problem;
typedef enum cat89_constraint_result {
    CAT89_CONSTRAINT_UNKNOWN = 0,
    CAT89_CONSTRAINT_SAT = 1,
    CAT89_CONSTRAINT_UNSAT = 2
} cat89_constraint_result;
typedef struct cat89_constraint_options {
    size_t work_limit;
    unsigned timeout_ms;
} cat89_constraint_options;
cat89_status cat89_constraint_new(const cat89_allocator *, cat89_constraint_problem **);
void cat89_constraint_release(cat89_constraint_problem *);
cat89_status cat89_constraint_variable(cat89_constraint_problem *, size_t, size_t *);
cat89_status cat89_constraint_equal(cat89_constraint_problem *, size_t, size_t);
cat89_status cat89_constraint_unequal(cat89_constraint_problem *, size_t, size_t);
cat89_status cat89_constraint_table(cat89_constraint_problem *, size_t, const size_t *,
                                    size_t, const size_t *);
size_t cat89_constraint_variable_count(const cat89_constraint_problem *);
cat89_status cat89_constraint_validate(const cat89_constraint_problem *,
                                      const size_t *, size_t, int *);
typedef struct cat89_opt_problem cat89_opt_problem;
typedef struct cat89_opt_bounds {
    int has_lower;
    int has_upper;
    double lower;
    double upper;
} cat89_opt_bounds;
typedef struct cat89_opt_variable {
    cat89_opt_bounds bounds;
    double cost;
    int integral;
} cat89_opt_variable;
typedef struct cat89_networkopt_arc {
    size_t tail;
    size_t head;
    cat89_opt_variable flow;
} cat89_networkopt_arc;
typedef enum cat89_opt_result {
    CAT89_OPT_UNKNOWN = 0, CAT89_OPT_OPTIMAL, CAT89_OPT_FEASIBLE,
    CAT89_OPT_INFEASIBLE, CAT89_OPT_UNBOUNDED, CAT89_OPT_INFEASIBLE_OR_UNBOUNDED
} cat89_opt_result;
typedef struct cat89_opt_options {
    double tolerance;
    double relative_gap;
    unsigned time_limit_ms;
} cat89_opt_options;
cat89_status cat89_networkopt_model(size_t, const double *, size_t,
    const cat89_networkopt_arc *, const cat89_allocator *, cat89_opt_problem **);
void cat89_opt_release(cat89_opt_problem *);
int petrell_cat89_has_highs(void);
cat89_status petrell_cat89_optimize(const cat89_opt_problem *,
    const cat89_opt_options *, double *, size_t, cat89_opt_result *, double *);
int petrell_cat89_has_z3(void);
cat89_status petrell_cat89_solve(const cat89_constraint_problem *, int,
    const cat89_constraint_options *, size_t *, size_t, cat89_constraint_result *);
""")
ffibuilder.set_source("cat89._native", """
#include <cat89.h>
#include <cat89/finset.h>
#include <cat89/finset_reachability.h>
#include <cat89/free.h>
#include <cat89/fixpoint.h>
#include <cat89/span.h>
#include <cat89/finset_transition.h>
#include <cat89/finset_expr.h>
#include <cat89/constraint.h>
#include <cat89/networkopt.h>
#ifdef PETRELL_CAT89_WITH_HIGHS
#include <cat89/solver_highs.h>
#endif
#include <cat89/solver_native.h>
#ifdef PETRELL_CAT89_WITH_Z3
#include <cat89/solver_z3.h>
#endif

static int petrell_cat89_has_highs(void)
{
#ifdef PETRELL_CAT89_WITH_HIGHS
    return 1;
#else
    return 0;
#endif
}

static cat89_status petrell_cat89_optimize(const cat89_opt_problem *p,
    const cat89_opt_options *options, double *x, size_t count,
    cat89_opt_result *out, double *objective)
{
#ifdef PETRELL_CAT89_WITH_HIGHS
    return cat89_opt_solve(p, cat89_solver_highs_run, NULL, options,
                          x, count, out, objective);
#else
    (void)p;
    (void)options;
    (void)x;
    (void)count;
    (void)objective;
    *out = CAT89_OPT_UNKNOWN;
    return CAT89_NOT_SUPPORTED;
#endif
}

static int petrell_cat89_has_z3(void)
{
#ifdef PETRELL_CAT89_WITH_Z3
    return 1;
#else
    return 0;
#endif
}

static cat89_status petrell_cat89_solve(const cat89_constraint_problem *problem,
    int use_z3, const cat89_constraint_options *options, size_t *assignment,
    size_t count, cat89_constraint_result *out)
{
    cat89_constraint_solver solver = cat89_solver_native_run;
    if (use_z3)
    {
#ifdef PETRELL_CAT89_WITH_Z3
        solver = cat89_solver_z3_run;
#else
        *out = CAT89_CONSTRAINT_UNKNOWN;
        return CAT89_NOT_SUPPORTED;
#endif
    }
    return cat89_constraint_solve(problem, solver, NULL, options, assignment,
                                  count, out);
}
""", include_dirs=[str(root / "include")], extra_objects=[str(native_archive())],
     extra_compile_args=[optimization],
     define_macros=([("PETRELL_CAT89_WITH_Z3", "1")] if with_z3 else []) +
                   ([("PETRELL_CAT89_WITH_HIGHS", "1")] if with_highs else []),
     extra_link_args=z3_libs + highs_libs)
