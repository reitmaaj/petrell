PYTHON ?= python3
PROTEUS_SOURCE ?= $(abspath ../proteus)

.PHONY: test test-proteus bench
test: test-proteus

test-proteus:
	PYTHONPATH="$(PROTEUS_SOURCE)" $(PYTHON) -m tools.test_proteus

bench:
	PYTHONPATH="$(PROTEUS_SOURCE)" $(PYTHON) -m tools.bench_proteus
