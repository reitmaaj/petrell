# cat89 Python binding

Out-of-line CFFI API-mode binding for the pinned libcat89 performance branch.
Build against a clean checkout at the exact revision in cat89/_build.py:

From the Petrell repository root, with the sibling libcat89 checkout at
the pinned revision:

    make binding
    make binding OPT=-O3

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
