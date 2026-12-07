PYTHON ?= python
CAT89_SOURCE ?= $(abspath ../libcat89)
OPT ?= -O2

.PHONY: binding

# Recompile both libcat89 and the CFFI extension, then reinstall.
binding:
	CAT89_SOURCE="$(CAT89_SOURCE)" CAT89_OPT="$(OPT)" $(PYTHON) -m pip install --force-reinstall --no-deps --no-cache-dir ./bindings/cat89

.PHONY: test-binding test-categorical bench-categorical

test-binding:
	$(PYTHON) -m unittest discover -s bindings/cat89/tests -v

test-categorical:
	PETRELL_PRESENTATION=symbolic $(PYTHON) -m unittest discover -s tests/categorical -v

SCENARIO ?= catalaunian_plains
RUNTHROUGH ?= ridge_battle
VIEWER ?= aetius

# Whole checked runthrough; include all inference and state validation.
bench-categorical:
	PETRELL_PRESENTATION=symbolic /usr/bin/time -v $(PYTHON) -m petrell.categorical examples/categorical/$(SCENARIO)/game.json --runthrough examples/categorical/$(SCENARIO)/runthroughs/$(RUNTHROUGH).json --human $(VIEWER) --presentation symbolic >/dev/null
