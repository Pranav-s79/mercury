# ADR 0001: ALU keeps separate set-less-than comparators

Status: accepted
Date: 2026-10-28

## Context
SLT and SLTU can be derived from the subtractor's carry and sign bits, or
built as two comparators next to it.

## Options
- Derive from the subtractor: fewer cells, but result selection then waits
  for the whole carry chain plus an overflow correction.
- Separate comparators: more cells, shorter and easier to read.

## Decision
Separate comparators. On run 20261027T160000Z-synth-alu-2201 the derived
version saved 29 cells and lost 0.25 ns.

## Consequences
The cell budget of 900 has less slack. Revisit only if area becomes the
failing check, not to chase a smaller netlist for its own sake.

Linked from: alu/DEC-5
