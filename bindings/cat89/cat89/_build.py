"""Build the native library separately from the generated CFFI C code."""
import atexit
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

from cffi import FFI

REVISION = "35bc94d3522aad2c691be43c5407dcc54de4a90c"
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
extensions = ["free", "finset", "span", "reachability", "fixpoint", "solver_native", "finset_transition", "finset_expr", "ordinal_query", "game_search_native", "game_program", "networkopt"]
if with_highs:
    extensions.append("solver_highs")
highs_cflags = shlex.split(os.environ.get("HIGHS_CFLAGS", "-isystem /usr/include/highs -Wno-error=unused-function"))
highs_libs = shlex.split(os.environ.get("HIGHS_LIBS", "-lhighs")) if with_highs else []
if with_z3:
    extensions.append("solver_z3")
z3_cflags = shlex.split(os.environ.get("Z3_CFLAGS", ""))
z3_libs = shlex.split(os.environ.get("Z3_LIBS", "-lz3")) if with_z3 else []


with_openspiel = os.environ.get("CAT89_WITH_OPENSPIEL", "0")
if with_openspiel not in ("0", "1"):
    raise ValueError("CAT89_WITH_OPENSPIEL must be 0 or 1")
with_openspiel = with_openspiel == "1"
openspiel_libs = shlex.split(os.environ.get(
    "OPENSPIEL_LIBS", "-lcat89_game_openspiel")) if with_openspiel else []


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
typedef struct cat89_query_index cat89_query_index;
cat89_status cat89_query_rows(const size_t *, size_t, const size_t *,
    const size_t *, size_t, size_t *, size_t, size_t *);
cat89_status cat89_query_choose(const size_t *, size_t, const size_t *,
    size_t, const size_t *, const size_t *, size_t *);
cat89_status cat89_query_index_new(const size_t *, size_t, size_t,
    const size_t *, const cat89_allocator *, cat89_query_index **);
void cat89_query_index_release(cat89_query_index *);
cat89_status cat89_query_probe(const cat89_query_index *, const size_t *,
    size_t, const size_t *, size_t *);
cat89_status cat89_query_distinct(const size_t *, size_t, size_t,
    const cat89_allocator *, size_t *, size_t *, size_t *);
cat89_status cat89_query_pairs(const cat89_query_index *, const size_t *,
    size_t, size_t *, size_t *, size_t, size_t *, size_t *, size_t *);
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




typedef struct cat89_game_state cat89_game_state;
typedef size_t cat89_game_action;

typedef struct cat89_game
{
    void *ctx;
    size_t player_count;
    size_t action_count;
    size_t max_length;
    double min_utility;
    double max_utility;
    int zero_sum;
    cat89_status (*initial)(void *, cat89_game_state **);
    void (*release)(void *, cat89_game_state *);
    cat89_status (*player)(void *, const cat89_game_state *, size_t *);
    cat89_status (*actions)(void *, const cat89_game_state *,
                            cat89_game_action *, size_t, size_t *);
    cat89_status (*child)(void *, const cat89_game_state *,
                          cat89_game_action, cat89_game_state **);
    cat89_status (*returns)(void *, const cat89_game_state *, double *, size_t);
} cat89_game;

cat89_status cat89_game_validate(const cat89_game *game);
cat89_status cat89_game_player(const cat89_game *game,
    const cat89_game_state *state, size_t *player);
cat89_status cat89_game_actions(const cat89_game *game,
    const cat89_game_state *state, cat89_game_action *actions,
    size_t capacity, size_t *count);
cat89_status cat89_game_child(const cat89_game *game,
    const cat89_game_state *state, cat89_game_action action,
    cat89_game_state **out);
cat89_status cat89_game_returns(const cat89_game *game,
    const cat89_game_state *state, double *values, size_t count);




typedef cat89_status (*cat89_game_search_evaluator)(void *ctx,
    const cat89_game_state *state, double *values, size_t count);


typedef cat89_status (*cat89_game_search_prior_fn)(void *ctx,
    const cat89_game_state *state, const cat89_game_action *actions,
    size_t count, double *probabilities);

typedef struct cat89_game_search_problem
{
    const cat89_game *game;
    const cat89_game_state *root;
    cat89_game_search_evaluator evaluate;
    void *evaluate_ctx;
    cat89_game_search_prior_fn prior;
    void *prior_ctx;
} cat89_game_search_problem;


typedef struct cat89_game_search_options
{
    size_t depth;
    size_t simulations;
    size_t node_limit;
    size_t seed;
    int mcts_puct;          
    double mcts_exploration; 
} cat89_game_search_options;

typedef struct cat89_game_search_result
{
    cat89_game_action action;
    double value;
    int exact;
    int has_value;
    int has_nodes;
    size_t nodes;
    int has_simulations;
    size_t simulations;
} cat89_game_search_result;

typedef cat89_status (*cat89_game_search_solver)(void *ctx,
    const cat89_game_search_problem *, const cat89_game_search_options *,
    cat89_game_search_result *);

cat89_status cat89_game_search(const cat89_game_search_problem *problem,
    cat89_game_search_solver solver, void *ctx,
    const cat89_game_search_options *options, cat89_game_search_result *result);


cat89_status cat89_game_search_evaluate(const cat89_game_search_problem *problem,
    const cat89_game_state *state, double *values, size_t count);


cat89_status cat89_game_search_prior(const cat89_game_search_problem *problem,
    const cat89_game_state *state, const cat89_game_action *actions,
    size_t count, double *probabilities);


int petrell_cat89_has_openspiel(void);
cat89_status petrell_cat89_game_search(const cat89_game_search_problem *,
    int, const cat89_game_search_options *, cat89_game_search_result *);



typedef struct cat89_game_program_expr
{
    const cat89_expr_node *nodes;
    size_t node_count;
    const size_t *operands;
    size_t operand_count;
} cat89_game_program_expr;

typedef struct cat89_game_program_write
{
    size_t field;
    size_t cell;
    const cat89_game_program_expr *value;
} cat89_game_program_write;

typedef struct cat89_game_program_action
{
    size_t player;
    const cat89_game_program_expr *guard;
    const cat89_game_program_write *writes;
    size_t write_count;
    const cat89_game_program_expr *ensures;
} cat89_game_program_action;

typedef struct cat89_game_program_feature
{
    const cat89_game_program_expr *when;
    double weight;
} cat89_game_program_feature;

typedef struct cat89_game_program_desc
{
    const size_t *domains;
    size_t type_count;
    size_t bool_type;
    size_t player_type;
    const cat89_expr_table *fields;
    size_t field_count;
    const cat89_game_program_action *actions;
    size_t action_count;
    size_t max_length;
    const cat89_game_program_expr *controller;
    const cat89_game_program_expr *terminal;
    const cat89_game_program_expr *invariant;
    const cat89_game_program_expr *win[2];
    const cat89_game_program_feature *features;
    size_t feature_count;
    int terminal_no_actions;
    const unsigned char *mutable_fields;
} cat89_game_program_desc;

typedef struct cat89_game_program cat89_game_program;

cat89_status cat89_game_program_new(const cat89_game_program_desc *,
    cat89_game_program **out);
void cat89_game_program_release(cat89_game_program *program);


const cat89_game *cat89_game_program_game(const cat89_game_program *program);
size_t cat89_game_program_cells(const cat89_game_program *program);


cat89_status cat89_game_program_state_new(cat89_game_program *program,
    const size_t *values, size_t count, size_t revision,
    cat89_game_state **out);
cat89_status cat89_game_program_state_copy(const cat89_game_program *program,
    const cat89_game_state *state, size_t *values, size_t count,
    size_t *revision);


cat89_status cat89_game_program_evaluate(void *program,
    const cat89_game_state *state, double *values, size_t count);

cat89_status cat89_game_program_perft(cat89_game_program *,
    const cat89_game_state *, size_t, size_t, size_t *, size_t *);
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
#include <cat89/ordinal_query.h>
#include <cat89/constraint.h>
#include <cat89/networkopt.h>
#ifdef PETRELL_CAT89_WITH_HIGHS
#include <cat89/solver_highs.h>
#endif
#include <cat89/solver_native.h>
#include <cat89/game_search_native.h>
#include <cat89/game_program.h>
#ifdef PETRELL_CAT89_WITH_OPENSPIEL
#include <cat89/game_search_openspiel.h>
#endif

static int petrell_cat89_has_openspiel(void)
{
#ifdef PETRELL_CAT89_WITH_OPENSPIEL
    return 1;
#else
    return 0;
#endif
}

static cat89_status petrell_cat89_game_search(
    const cat89_game_search_problem *p, int provider,
    const cat89_game_search_options *options, cat89_game_search_result *out)
{
    cat89_game_search_solver solver = cat89_game_search_native_alphabeta;
    if (provider != 0)
    {
#ifdef PETRELL_CAT89_WITH_OPENSPIEL
        if (provider == 1)
            solver = cat89_game_search_openspiel_alphabeta;
        else if (provider == 2)
            solver = cat89_game_search_openspiel_mcts;
        else
            return CAT89_INVALID;
#else
        return CAT89_NOT_SUPPORTED;
#endif
    }
    return cat89_game_search(p, solver, NULL, options, out);
}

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
                   ([("PETRELL_CAT89_WITH_OPENSPIEL", "1")] if with_openspiel else []) +
                   ([("PETRELL_CAT89_WITH_HIGHS", "1")] if with_highs else []),
     extra_link_args=z3_libs + highs_libs + openspiel_libs)
