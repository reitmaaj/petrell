PYTHON ?= python
CAT89_SOURCE ?= $(abspath ../libcat89)
OPT ?= -O2

.PHONY: binding

# Recompile both libcat89 and the CFFI extension, then reinstall.
binding:
	CAT89_SOURCE="$(CAT89_SOURCE)" CAT89_OPT="$(OPT)" $(PYTHON) -m pip install --force-reinstall --no-deps --no-cache-dir ./bindings/cat89
