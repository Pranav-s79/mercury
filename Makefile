# agentflow bench. Run inside WSL2 Ubuntu 24.04 (or env/Dockerfile).
# Every target goes through flow/digest.py: a digest of 60 lines or less on stdout, the full log
# in runs/<id>/full.log. The digest's first line carries the flow exit code
# (0 pass, 1 fail, 2 error, 3 inconclusive, 4 skipped); make itself reports any nonzero as failure.

TOOL  := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
BLK   ?= $(firstword $(notdir $(patsubst %/,%,$(wildcard designs/*/))))
TESTS ?= all
PD    ?= 1
SEED  ?= 1
VENV  ?= /opt/agentflow-venv
PY    := $(VENV)/bin/python3
export PATH := $(VENV)/bin:$(PATH)
D     := $(PY) $(TOOL)/flow/digest.py
ROLES := $(basename $(notdir $(wildcard $(TOOL)/flow/roles/*.md)))

.PHONY: next go approve reject retry sign new job done recall ref lint sim formal synth mutate gate0 gate1 gate2 gate3 pd grade agents-check versions selftest

# Not a digest: recall already prints at most 3000 characters.
recall:
	@$(PY) $(TOOL)/flow/membank.py recall $(BLK) -- "$$Q"
ref:
	@$(D) ref-$(BLK) -- $(PY) $(TOOL)/flow/sim.py ref $(BLK)
lint:
	@$(D) lint-$(BLK) -- $(PY) $(TOOL)/flow/sim.py lint $(BLK)
sim:
	@$(D) sim-$(BLK) -- $(PY) $(TOOL)/flow/sim.py sim $(BLK) --tests $(TESTS)
formal:
	@$(D) formal-$(BLK) -- $(PY) $(TOOL)/flow/sim.py formal $(BLK)
synth:
	@$(D) synth-$(BLK) -- $(PY) $(TOOL)/flow/sim.py synth $(BLK)
mutate:
	@$(D) mutate-$(BLK) -- $(PY) $(TOOL)/flow/mutate.py $(BLK)
gate0 gate1 gate2 gate3:
	@$(D) $@-$(BLK) -- $(PY) $(TOOL)/flow/gate.py $(subst gate,G,$@) $(BLK)
pd:
	@$(D) pd$(PD)-$(BLK)-s$(SEED) -- bash $(TOOL)/env/run_orfs.sh $(BLK) $(SEED) $(PD)

# Who does what next. next runs nothing; the others are refused inside an agent run.
O := $(PY) $(TOOL)/flow/orchestrate.py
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
sign:
	@$(PY) $(TOOL)/flow/lock.py sign $(BLK)
# A new block from a spec: make new BLK=fifo SPEC=path/to/spec.md
new:
	@$(PY) $(TOOL)/flow/init.py new $(BLK) "$(SPEC)"
# For an open AI session that hands jobs to its own sub-agents (flow/session.py).
job:
	@$(PY) $(TOOL)/flow/session.py job
done:
	@$(PY) $(TOOL)/flow/session.py done $(TOKENS)

# Human only: the grader lives outside the bench and is refused inside an agent run.
grade:
	@if [ -n "$$AGENTFLOW_ROLE" ]; then echo "error: make grade is for humans"; exit 2; fi
	@$(D) grade-$(BLK) -- $(PY) ../agentflow-hidden/grade.py $(BLK)

agents-check:
	@$(D) agents-check -- sh -c '$(PY) $(TOOL)/flow/dispatch.py --check-names && $(PY) $(TOOL)/flow/dispatch.py --selftest && \
	  for r in $(ROLES); do echo "== $$r"; $(PY) $(TOOL)/flow/dispatch.py $$r --blk $(BLK) --dry-run || exit $$?; done'

versions:
	@$(D) versions -- bash $(TOOL)/env/versions.sh

selftest:
	@$(D) selftest -- sh -c '$(PY) $(TOOL)/flow/common.py && $(PY) $(TOOL)/flow/test_membank.py && $(PY) $(TOOL)/flow/test_runners.py && $(PY) $(TOOL)/flow/test_orchestrate.py && $(PY) $(TOOL)/ideas/routing/test_routing.py && $(PY) $(TOOL)/flow/test_project.py && DIGEST_SELFTEST=1 $(PY) $(TOOL)/flow/digest.py'
