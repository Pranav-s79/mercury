# ADR 0002: misaligned data accesses trap

Status: accepted
Date: 2026-10-16

## Context
RV32I lets an implementation either complete a misaligned access or trap.
Data memory is one 32-bit word wide and every instruction has one cycle.

## Options
- Split into two transactions: needs a stall, state in lsu and a ready
  handshake on the data port.
- Two-port memory reading both words: breaks the LUT RAM mapping.
- Trap: a comparator on the low address bits.

## Decision
Trap with cause 4 for loads and 6 for stores, tval set to the address.

## Consequences
lsu stays stateless. Compiled code must keep natural alignment. core's
priority chain gains two entries, and a pipeline in phase 3 may reopen this.

Linked from: lsu/DEC-6
