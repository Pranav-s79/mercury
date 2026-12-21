# next_pc decisions

- DEC-1 (2026-10-03): Two adders, pc+4 and pc+imm, run in parallel and two muxes pick; the JALR sum is taken from the ALU rather than built here.
- DEC-2 (2026-10-07): pc_plus4 is exported so that JAL and JALR link values need no third adder in core.
- DEC-3 (2026-10-13): Bit 0 of a JALR result is cleared here, at the target mux, not inside the ALU.
- DEC-4 (2026-10-24): Alignment of every computed target is checked, whether or not the instruction redirects, to keep target_misaligned off the taken path.
- DEC-5 (2026-11-05): Supersedes DEC-4: an untaken branch with a misaligned offset must not trap, so the flag is now ANDed with redirect (next_pc/RTL-2). Recorded in [adr/0006](../../../docs/adr/0006-next_pc-misaligned-on-jump.md).
- DEC-6 (2026-11-17): target doubles as the trap value port, so core does not recompute the faulting address.
- DEC-7 (2026-11-30): A carry-select version of the pc+imm adder was measured and rejected, FPGA carry chains beat it at 32 bits.
- DEC-8 (2026-12-11): redirect is jal OR jalr OR branch_taken with no priority encoding; control_unit guarantees at most one of branch, jal and jalr.
