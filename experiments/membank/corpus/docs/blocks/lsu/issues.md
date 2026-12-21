# lsu issues

- RTL-1 [fixed] (2026-10-07): SH at offset 2 wrote lanes 1 and 2: the strobe was shifted by offset[1] instead of the 2-bit offset.
- RTL-2 [fixed] (2026-10-15): LB from offset 3 returned the byte from offset 1 because shift amount was {offset, 2'b00}.
- VERIF-1 [fixed] (2026-10-23): Testbench compared load_data for stores and failed spuriously at cycle 14.
- RTL-3 [fixed] (2026-10-30): LHU sign-extended when mem_rdata[15] was 1; funct3 101 fell into the F3_H arm.
- VERIF-2 [fixed] (2026-11-04): wstrb assertion sampled one cycle late and passed with strobes high on a load.
- VERIF-3 [fixed] (2026-11-17): Formal property !(store_misaligned && wstrb != 0) failed at step 1 with addr = 0x0001_0002, funct3 = 010, run 20261117T100500Z-formal-lsu-8b31. The block alone had no gating.
- PD-1 [fixed] (2026-11-22): Input-to-output path addr[0] to load_data[31] missed 8 ns by 0.2 ns before the default input delay was corrected.
- RTL-4 [wontfix] (2026-11-23): Lint: funct3[2] unused in the store path. Correct by construction.
- PD-2 [fixed] (2026-11-28): dmem_wstrb arrived 0.35 ns after dmem_wdata once alignment masking was in series; run 20261128T152000Z-pd-core-5d40.
- RTL-5 [open] (2026-12-01): wstrb of 4'b0011 << offset would spill to 0110 for offset 1; only the core's trap keeps it harmless.
- SPEC-1 [open] (2026-12-04): Spec does not define load_data for reserved funct3 011, 110 and 111; RTL currently returns the raw word.
- VERIF-4 [fixed] (2026-12-07): Byte-store test never writes two adjacent bytes back to back, so lane retention in data memory is unproven.
- RTL-6 [fixed] (2026-12-07): mem_wdata for SB replicated store_data[15:8] in lane 1 after a refactor.
- RTL-7 [fixed] (2026-12-09): The hand-written two-level load mux swapped bytes 1 and 2 at offset 1: LBU returned 0xCD where 0xAB was expected, run 20261209T084500Z-gate1-lsu-3fa1.
- PD-3 [wontfix] (2026-12-12): load_data[31:8] sign fill has fanout 24 from one net and is the second worst path at 7.4 ns.
- VERIF-5 [open] (2026-12-16): Mutant that drops !mem_write from the wstrb override survives the public tests.
- RTL-8 [open] (2026-12-19): store_misaligned is computed for funct3 values with bit 2 set as well; harmless but the cover report flags it unreachable.
