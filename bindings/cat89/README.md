# cat89 Python binding

Out-of-line CFFI API-mode binding for the pinned reconciled libcat89 main revision.
Build against a clean checkout at the exact revision in cat89/_build.py:

From the Petrell repository root, with the sibling libcat89 checkout at
the pinned revision:

    make binding
    make binding OPT=-O3
    make binding WITH_Z3=1
    make binding WITH_HIGHS=1
    make binding WITH_Z3=1 WITH_HIGHS=1

Override PYTHON or CAT89_SOURCE as needed. The target forces a fresh
installation without reinstalling dependencies; it assumes cffi is
already installed in the target Python environment. For a first
installation, use pip with dependencies enabled:

    CAT89_SOURCE=/absolute/path/to/libcat89 python -m pip install ./bindings/cat89

Both the separate native archive and the generated CFFI extension use
-O2 by default; CAT89_OPT accepts -O0, -O1, -O2 or -O3. The Makefile
passes OPT as CAT89_OPT. The clean exact-revision check remains enforced.

Run the binding tests from the repository root:

    python -m unittest discover -s bindings/cat89/tests -v

The build compiles libcat89 separately with strict C89 and PIC, then links
the archive into the generated extension. This first increment targets Linux.
No Python CFFI dependency enters the legacy PMR backend.

Wrappers retain their parent objects; native owned results use ffi.gc.
Borrowed objects live as long as their category. Equality is explicit.
The binding covers the operations required for the initial Petrell backend,
not the full libcat89 API. Do not pass raw pointers across FFI wrappers or
share a mutable category backend between concurrent threads.

The archive uses libcat89's dependency resolver to select its sources.
The default build includes the native finite-domain constraint solver.
WITH_Z3=1 (or CAT89_WITH_Z3=1 for direct pip builds) additionally selects
the Z3 adapter; Z3 development headers and library are required only then.
Z3_CFLAGS and Z3_LIBS override compiler/linker arguments. The Python
ConstraintProblem wrapper exposes equality, disequality and allowed
tuple tables, with explicit sat/unsat/unknown and independently validated
SAT assignments. The existing game evaluator still uses its join plan;
this binding adds no new runtime selection policy.
The finite transition binding applies simultaneous point assignments to an
immutable family of native maps, including conflict rejection.

The expression binding accepts topologically ordered, nominally typed
DAGs of constants, input columns, total lookups, equality, Boolean
operators and conditionals. libcat89 validates and executes them without
Python callbacks. Boolean fibre reduction implements exists and forall.

The ordinal query binding exposes bounded Cartesian enumeration,
conjunction ordering, stable distinct projections and reusable equality
indexes. JoinProbe streams matching pairs in bounded batches; duplicate
keys retain ascending witness order and no dense join matrix is allocated.

## Game search

Native alpha-beta is included by default. To enable OpenSpiel, build the
libcat89 game_search_openspiel CMake project against the pinned upstream
OpenSpiel revision (see its README). Then link its shared C ABI provider:

    OPENSPIEL_LIBS="-L/absolute/path/to/build/openspiel -Wl,-rpath,/absolute/path/to/build/openspiel -lcat89_game_openspiel" make binding WITH_OPENSPIEL=1

The search_game binding accepts immutable states and synchronous callbacks;
the provider owns search, while the callback model remains the host's
responsibility. Exceptions from callbacks propagate to Python. The binding
must not be used concurrently with mutation of a model or its states.

## Network optimization

The network flow wrapper and native interfaces are present in every binding build.
Enable HiGHS with `make binding WITH_HIGHS=1`; development headers and the
shared library are required. Override `HIGHS_CFLAGS` and `HIGHS_LIBS` for
nonstandard installations. The default flags include a narrowly scoped
workaround for an unused static declaration in HiGHS 1.14 headers.
