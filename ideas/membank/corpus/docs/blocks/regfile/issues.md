# regfile issues

- PD-1 [fixed] (2026-10-11): Synthesis reported 1024 FDRE and zero RAM32M; run 20261011T130000Z-gate0-regfile-61aa.
- VERIF-1 [fixed] (2026-10-20): Testbench expected the new value in the write cycle and failed on addi x5, x5, 1.
- RTL-1 [fixed] (2026-12-06): Gate-level sim showed rs1_data = X for x0-adjacent reads after a write with rd_addr = 0, cycle 3 of 20261206T220000Z-gate2-regfile-b0d4.
- VERIF-2 [fixed] (2026-12-08): No directed test writes x31 then reads it on both ports in the same cycle.
- RTL-2 [wontfix] (2026-12-09): Lint flags the initial block as non-synthesizable; Vivado honours it and ASIC is out of scope for this phase.
- SPEC-1 [open] (2026-12-11): Spec promises registers read zero after reset, but reset does not reach the file. Text or RTL must change; needs a human signature.
- PD-2 [open] (2026-12-15): Read mux of the flop implementation is 1410 cells, 88 percent of the 1600 budget.
- VERIF-3 [open] (2026-12-17): Formal equivalence to the reference model is inconclusive at depth 20 because array state is unconstrained.
- RTL-3 [open] (2026-12-20): rs2_data path is 0.3 ns slower than rs1_data with identical source; unexplained.
