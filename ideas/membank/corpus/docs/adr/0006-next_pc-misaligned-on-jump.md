# ADR 0006: misaligned targets are reported on the jump

Status: accepted
Date: 2026-11-05

## Context
Without the C extension, instructions sit on 4-byte boundaries. A bad
target can be reported by the jumping instruction or by the later fetch.

## Options
- Let the fetch fault: simple, but trap_pc then names an address with no
  instruction and the link register has already been written.
- Flag it on the jump, only when the jump or branch is actually taken.

## Decision
Flag on the jump. core treats it as an exception, so rd and PC stay put.

## Consequences
next_pc needs redirect in the flag term, which puts branch_taken into the
exception chain and therefore into commit.

Linked from: next_pc/DEC-5
