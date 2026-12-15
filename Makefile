PYTHON ?= python
CAT89_SOURCE ?= $(abspath ../libcat89)
OPT ?= -O2
WITH_Z3 ?= 0
WITH_OPENSPIEL ?= 0
WITH_HIGHS ?= 0

.PHONY: binding

# Recompile both libcat89 and the CFFI extension, then reinstall.
binding:
	$(PYTHON) -c 'import shutil; shutil.rmtree("bindings/cat89/build", ignore_errors=True)'
	CAT89_SOURCE="$(CAT89_SOURCE)" CAT89_OPT="$(OPT)" CAT89_WITH_Z3="$(WITH_Z3)" CAT89_WITH_OPENSPIEL="$(WITH_OPENSPIEL)" CAT89_WITH_HIGHS="$(WITH_HIGHS)" $(PYTHON) -m pip install --force-reinstall --no-deps --no-cache-dir ./bindings/cat89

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

.PHONY: interregnum bench-interregnum

SIZE ?= standard
DAYS ?= 30
WORLD_SEED ?= 7
SEED ?= 7
ROUNDS ?= 1000000
PHASE ?= 5
GEOGRAPHY ?= legacy
WORLD ?= build/interregnum/$(SIZE)-$(DAYS)-p$(PHASE).json
CLOSED_ROAD ?=
FAILED_HARVEST ?=

interregnum:
	$(PYTHON) -m examples.categorical.interregnum.generate --size $(SIZE) --days $(DAYS) --phase $(PHASE) --geography $(GEOGRAPHY) --seed $(WORLD_SEED) $(if $(FAILED_HARVEST),--failed-harvest $(FAILED_HARVEST)) $(foreach road,$(CLOSED_ROAD),--closed-road $(road)) --output "$(WORLD)"

bench-interregnum: interregnum
	/usr/bin/time -v $(PYTHON) -m petrell.categorical "$(WORLD)" --simulate --rounds $(ROUNDS) --seed $(SEED)

.PHONY: experiment-interregnum report-interregnum

SUITE ?= smoke
JOBS ?= 1
EXPERIMENT_DIR ?= build/interregnum/experiments/$(SUITE)
EXPERIMENT_FLAGS ?=

experiment-interregnum:
	$(PYTHON) -m examples.categorical.interregnum.experiments.runner --suite "$(SUITE)" --output "$(EXPERIMENT_DIR)" --jobs $(JOBS) --rounds $(ROUNDS) $(EXPERIMENT_FLAGS)

report-interregnum:
	$(PYTHON) -m examples.categorical.interregnum.experiments.report "$(EXPERIMENT_DIR)"

.PHONY: bench-interregnum-optimization
RESERVE_DAYS ?= 4
ROAD_CAPACITY ?= 8
REPEATS ?= 5
SNAPSHOT_ROUNDS ?= 0
OPTIMIZATION_FLAGS ?=

bench-interregnum-optimization:
	$(PYTHON) -m examples.categorical.interregnum.experiments.optimization --size $(SIZE) --days $(DAYS) --phase $(PHASE) --world-seed $(WORLD_SEED) --seed $(SEED) --snapshot-rounds $(SNAPSHOT_ROUNDS) --reserve-days $(RESERVE_DAYS) --road-capacity $(ROAD_CAPACITY) --repeats $(REPEATS) $(if $(FAILED_HARVEST),--failed-harvest $(FAILED_HARVEST)) $(foreach road,$(CLOSED_ROAD),--closed-road $(road)) $(OPTIMIZATION_FLAGS)

.PHONY: test-pmr test-all

test-pmr:
	PETRELL_PRESENTATION=symbolic $(PYTHON) -m pytest -q -o addopts= tests --ignore=tests/categorical

test-all: test-pmr
	PETRELL_PRESENTATION=symbolic $(PYTHON) -m pytest -q -o addopts= tests/categorical
	PETRELL_PRESENTATION=symbolic $(PYTHON) -m pytest -q -o addopts= bindings/cat89/tests

PROTEUS_SOURCE ?= $(abspath ../proteus)
ROSETTA_SOURCE ?= $(abspath ../rosetta)
.PHONY: test-experimental-mechanics
test-experimental-mechanics:
	PYTHONPATH="$(PROTEUS_SOURCE):$(ROSETTA_SOURCE)" $(PYTHON) -c 'import proteus_bootstrap, rosetta_parser'
	PYTHONPATH="$(PROTEUS_SOURCE):$(ROSETTA_SOURCE)" $(PYTHON) -m unittest discover -s tests -p test_experimental_mechanics.py -v
	PYTHONPATH="$(ROSETTA_SOURCE)" $(PYTHON) -m unittest discover -s tests -p test_rosetta_realized.py -v
	PYTHONPATH="$(PROTEUS_SOURCE):$(ROSETTA_SOURCE)" $(PYTHON) -m unittest discover -s tests -p test_comparative_mechanics.py -v
	$(PYTHON) -m unittest discover -s tests -p test_finite_information.py -v
	$(PYTHON) -m unittest discover -s tests -p test_experimental_transport.py -v
	PYTHONPATH="$(PROTEUS_SOURCE):$(ROSETTA_SOURCE)" $(PYTHON) -m unittest discover -s tests -p test_mechanics_network.py -v
	PYTHONPATH="$(PROTEUS_SOURCE)" $(PYTHON) -m unittest discover -s tests -p test_proteus_profiles.py -v
	PYTHONPATH="$(PROTEUS_SOURCE):$(ROSETTA_SOURCE)" $(PYTHON) -m unittest discover -s tests -p test_representation.py -v
