# core issues

- RTL-1 [fixed] (2026-10-13): A faulting store still wrote memory: dmem_we used mem_write without commit. Store to 0x0001_1000 corrupted 0x0001_0000.
- RTL-2 [fixed] (2026-10-19): trap_pc captured next_pc instead of pc, off by 4 on every trap.
- VERIF-1 [fixed] (2026-10-28): Golden UART compare ignored trailing bytes, so a truncated output passed.
- RTL-3 [fixed] (2026-11-03): dmem_re stayed high after halt and drained the LED status register on every cycle.
- SPEC-1 [fixed] (2026-11-15): Priority between a misaligned and an unmapped load was unspecified; misaligned now wins.
- VERIF-2 [fixed] (2026-11-19): imem_fault was tied to 0 in the core testbench so cause 1 was never exercised.
- PD-1 [open] (2026-11-30): Critical path is imem to regfile read, ALU, data memory, load extend, writeback: 19.6 ns of 20, run 20261130T201500Z-pd-core-f7a3.
- PD-2 [open] (2026-12-12): commit to the register file write enable misses hold by 0.04 ns in the flattened run.
- RTL-4 [wontfix] (2026-12-02): halted gates dmem_re but not imem_addr; fetch continues to toggle after a trap.
- VERIF-3 [fixed] (2026-12-09): No test traps and then asserts reset to confirm halted clears and execution restarts at RESET_VECTOR.
- VERIF-4 [fixed] (2026-12-13): Gate 3 passed although halted rose one cycle late, because only UART bytes were compared (run 20261213T180000Z-gate3-core-2c9b).
- SPEC-2 [open] (2026-12-14): Spec says trap_tval is the instruction for illegal encodings but says nothing when the fetch itself faulted and is also illegal.
- RTL-5 [fixed] (2026-11-12): Core inherited the lax SYSTEM decode: ecall set for 0x000000F3, halting with cause 11 (control_unit/RTL-3).
- PD-3 [open] (2026-12-18): Flattening makes per-block slack attribution impossible from the timing report.
- VERIF-5 [open] (2026-12-19): Cycle count on rv32i_full is 1843 against 1843 reference but no gate compares it.
- RTL-6 [open] (2026-12-20): wb_data mux default also covers the unused wb_sel code 3, silently writing alu_result.
- PD-4 [wontfix] (2026-12-20): Request to add a false path through dmem_fault was refused; it is a real path into commit.
