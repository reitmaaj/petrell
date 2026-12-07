# cat89 Python binding

Out-of-line CFFI API-mode binding for the pinned libcat89 computational branch.
Build against a clean checkout at the exact revision in cat89/_build.py:

    CAT89_SOURCE=/absolute/path/to/libcat89 python -m pip install ./bindings/cat89
    python -m unittest discover -s bindings/cat89/tests -v

The build compiles libcat89 separately with strict C89 and PIC, then links
the archive into the generated extension. This first increment targets Linux.
No Python CFFI dependency enters the legacy PMR backend.

Wrappers retain their parent objects; native owned results use ffi.gc.
Borrowed objects live as long as their category. Equality is explicit.
The binding covers the operations required for the initial Petrell backend,
not the full libcat89 API. Do not pass raw pointers across FFI wrappers or
share a mutable category backend between concurrent threads.
