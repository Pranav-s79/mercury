# ADR 0004: clock targets for core and blocks

Status: accepted
Date: 2026-10-18

## Context
The single-cycle path crosses both asynchronous memories, so the core
cannot run near the speed any one block reaches.

## Options
- One period everywhere: blocks look trivially easy or core always fails.
- Separate targets: blocks tight, core realistic.

## Decision
core is constrained at 20 ns, each leaf block at 8 ns with estimated input
delays.

## Consequences
A block that meets 8 ns can still be on the core critical path. Block slack
is not proof of core timing; only a core pd run is.

Linked from: core/DEC-6
