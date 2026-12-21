# agentflow bench. Run inside WSL2 Ubuntu 24.04 (or env/Dockerfile).
# Every target goes through flow/digest.py: a digest of 60 lines or less on stdout, the full log
# in runs/<id>/full.log. The digest's first line carries the flow exit code
# (0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped); make itself reports any nonzero as failure.

BLK   ?= t1-uart
TESTS ?= all
PD    ?= 1
SEED  ?= 1
VENV  ?= /opt/agentflow-venv
PY    := $(VENV)/bin/python3
export PATH := $(VENV)/bin:$(PATH)
D     := $(PY) flow/digest.py
ROLES := $(basename $(notdir $(wildcard flow/roles/*.md)))

.PHONY: next go approve reject retry recall ref lint sim formal synth mutate gate0 gate1 gate2 gate3 pd grade agents-check versions selftest

# Not a digest: recall already prints at most 3000 characters.
recall:
	@$(PY) flow/membank.py recall $(BLK) -- "$$Q"
ref:
	@$(D) ref-$(BLK) -- $(PY) flow/sim.py ref $(BLK)
lint:
	@$(D) lint-$(BLK) -- $(PY) flow/sim.py lint $(BLK)
sim:
	@$(D) sim-$(BLK) -- $(PY) flow/sim.py sim $(BLK) --tests $(TESTS)
formal:
	@$(D) formal-$(BLK) -- $(PY) flow/sim.py formal $(BLK)
synth:
	@$(D) synth-$(BLK) -- $(PY) flow/sim.py synth $(BLK)
mutate:
	@$(D) mutate-$(BLK) -- $(PY) flow/mutate.py $(BLK)
gate0 gate1 gate2 gate3:
	@$(D) $@-$(BLK) -- $(PY) flow/gate.py $(subst gate,G,$@) $(BLK)
pd:
	@$(D) pd$(PD)-$(BLK)-s$(SEED) -- bash env/run_orfs.sh $(BLK) $(SEED) $(PD)

# Who does what next. next runs nothing; the others are refused inside an agent run.
O := $(PY) flow/orchestrate.py
next:
	@$(O) next $(if $(filter command,$(origin BLK)),$(BLK))
go:
	@$(O) go $(BLK) $(if $(UPTO),--upto $(UPTO)) $(if $(ONCE),--once)
approve:
	@$(O) approve $(BLK) $(STAGE)
reject:
	@$(O) reject $(BLK) $(STAGE) -- "$$WHY"
retry:
	@$(O) retry $(BLK)

# Human only: the grader lives outside the bench and is refused inside an agent run.
grade:
	@if [ -n "$$AGENTFLOW_ROLE" ]; then echo "error: make grade is for humans"; exit 2; fi
	@$(D) grade-$(BLK) -- $(PY) ../agentflow-hidden/grade.py $(BLK)

agents-check:
	@$(D) agents-check -- sh -c '$(PY) flow/dispatch.py --check-names && $(PY) flow/dispatch.py --selftest && \
	  for r in $(ROLES); do echo "== $$r"; $(PY) flow/dispatch.py $$r --blk $(BLK) --dry-run || exit $$?; done'

versions:
	@$(D) versions -- bash env/versions.sh

selftest:
	@$(D) selftest -- sh -c '$(PY) flow/common.py && $(PY) flow/test_membank.py && $(PY) flow/test_runners.py && $(PY) flow/test_orchestrate.py && $(PY) ideas/routing/test_routing.py && DIGEST_SELFTEST=1 $(PY) flow/digest.py'
