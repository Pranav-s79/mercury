# ADR 0003: register file has no reset

Status: accepted
Date: 2026-10-12

## Context
Clearing all registers on reset made every bit a flip-flop on the FPGA.

## Options
- Keep the reset and accept 1024 flops plus two 32:1 read muxes.
- A sequencer that zeroes one entry per cycle after reset: adds a state
  machine and delays the first instruction by 32 cycles.
- Drop the reset and use an initial block.

## Decision
Drop the reset. RISC-V leaves register values undefined after reset.

## Consequences
A warm reset keeps old register values; software must initialise what it
reads. ASIC flows ignore initial blocks and would need another answer.

Linked from: regfile/DEC-3
