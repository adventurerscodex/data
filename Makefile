# Top-level checks for the adventurers_codex data repository.
#
# Quick start:
#   make check    # the CI gate: schema tests + diff-tool base cases + semgrep + black
#   make format   # auto-format the Python test code with black
#   make diffs    # diff-tool demonstration (deliberately fails, see below)
#
# Target map:
#   check     everything that must pass in CI (the default goal)
#   test      the green Python test gate (schemas + diff-tool base cases)
#   schemas   just the v2/SRD schema tests (16 tests)
#   diffs     the full diff-tool suite, INCLUDING the fixture diff tests.
#             Those fixtures are intentionally corrupted (one obvious change
#             per property), so those 16 tests report the differences to
#             stdout and FAIL BY DESIGN. Use this to demonstrate/inspect
#             where a fixture differs; it is deliberately not part of `check`.
#   semgrep   static analysis over the Python test code
#   format    run black to auto-format the Python test code
#   fmt-check verify the Python test code is already black-formatted
#   clean     remove __pycache__

PYTHON      ?= python3
SEMGREP     ?= semgrep
BLACK       ?= black
SRD_TESTS   := v2/SRD/tests
# Directory the schema tests read their data files from. Override to validate
# a different SRD data tree, e.g.:  make schemas SRD_DATA_DIR=/path/to/srd
# (relative paths are resolved against the make invocation directory).
SRD_DATA_DIR ?= v2/SRD
# Where semgrep looks. Override, e.g.:  make semgrep SEMGREP_PATHS=.
SEMGREP_PATHS ?= $(SRD_TESTS)
# Python files covered by black / fmt-check.
PYTHON_PATHS  := $(wildcard $(SRD_TESTS)/*.py)

.DEFAULT_GOAL := check

.PHONY: all check test schemas diffs semgrep format fmt-check clean

all: check

## The CI gate. Every dependency here is expected to pass.
check: test semgrep fmt-check
	@echo "All checks passed."

test: schemas
	cd $(SRD_TESTS) && $(PYTHON) -m unittest test_diffs.DiffToolTest -v

schemas:
	cd $(SRD_TESTS) && SRD_DATA_DIR="$(abspath $(SRD_DATA_DIR))" $(PYTHON) -m unittest test_schemas -v

diffs:
	@echo "NOTE: the 16 fixture diff tests fail by design (the fixtures are"
	@echo "deliberately corrupted). The reports on stdout are the point."
	cd $(SRD_TESTS) && $(PYTHON) -m unittest test_diffs -v || \
		echo "(expected: 16 fixture failures, 0 unexpected)"

# semgrep is assumed to be installed here; it is installed separately in CI.
semgrep:
	@if command -v $(SEMGREP) >/dev/null 2>&1; then \
		$(SEMGREP) scan --config p/python --error --metrics=off $(SEMGREP_PATHS); \
	else \
		echo "error: semgrep is not on PATH (install it, or in CI use the " >&2; \
		echo "'Install semgrep' step that pip-installs it first)." >&2; \
		exit 1; \
	fi

# black is a dev dependency (requirements-dev.txt); it is installed in CI.
# `format` rewrites the sources; `fmt-check` is the no-rewrite gate used by
# `check` (and CI) — it exits non-zero if any file would be reformatted.
format:
	@if command -v $(BLACK) >/dev/null 2>&1; then \
		$(BLACK) $(PYTHON_PATHS); \
	else \
		echo "error: black is not on PATH (pip install -r requirements-dev.txt, " >&2; \
		echo "or in CI use the 'Install dev tools' step)." >&2; \
		exit 1; \
	fi

fmt-check:
	@if command -v $(BLACK) >/dev/null 2>&1; then \
		$(BLACK) --check --diff $(PYTHON_PATHS); \
	else \
		echo "error: black is not on PATH (pip install -r requirements-dev.txt, " >&2; \
		echo "or in CI use the 'Install dev tools' step)." >&2; \
		exit 1; \
	fi

clean:
	rm -rf $(SRD_TESTS)/__pycache__
