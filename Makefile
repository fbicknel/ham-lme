# Local GNU/Linux release workflow. Never publishes or tags.
.DEFAULT_GOAL := help
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.NOTPARALLEL:
PYTHON ?= python
SIGNING_KEY ?= BF3D477CBF25853AC9AB77FFE3776DA97E689D63
export SIGNING_KEY

.PHONY: help test testquick audit clean build checksum verify bundle release publish testduration
help:
	@printf '%s\n' 'test      Run all regression tests' 'testquick Run focused tests for the current change' 'testduration Run regression tests and show 15 slowest tests' 'audit     Run dependency and source security checks' 'clean     Remove generated release artifacts' 'build     Build wheel and sdist' 'checksum  Sign manifest checksums' 'verify    Verify signed checksums' 'bundle    Verify, archive and sign distribution' 'release   Clean, test, audit, build, sign and verify locally' 'publish   Prepare and verify GitHub draft (never publish)' 'Overrides: PYTHON, SIGNING_KEY'

test:
	$(PYTHON) -m pytest -q

# Review this selection with each PR. CI and release always run the full suite.
testquick:
	$(PYTHON) -m pytest -q tests/test_learn_o_meter.py tests/test_meter_display.py \
		tests/test_mastery_store.py tests/test_practice_evidence.py \
		tests/test_visual_history.py tests/test_question_history.py \
		tests/test_scoped_learning.py tests/test_tui.py \
		tests/test_quit_confirmation.py tests/test_quick_target.py

testduration:
	$(PYTHON) -m pytest -q --durations=15

audit:
	$(PYTHON) -m pip_audit --skip-editable
	$(PYTHON) -m bandit -r src --exit-zero

clean:
	rm -rf -- build dist
	rm -f -- CHECKSUM

build:
	$(PYTHON) scripts/release_local.py manifest
	$(PYTHON) -m build

checksum:
	$(PYTHON) scripts/release_local.py checksum

verify:
	$(PYTHON) scripts/release_local.py verify

bundle:
	$(PYTHON) scripts/release_local.py bundle

release:
	$(PYTHON) scripts/release_local.py preflight
	$(MAKE) clean
	$(MAKE) test
	$(MAKE) audit
	$(MAKE) build
	$(MAKE) checksum
	$(MAKE) bundle

publish:
	$(PYTHON) scripts/publish_release.py
