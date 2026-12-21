# control_unit decisions

- DEC-1 (2026-10-01): The decoder is one always_comb with every output defaulted first, then an opcode case. No ROM or microcode table.
- DEC-2 (2026-10-04): FENCE is accepted and does nothing; its fm, rd and rs1 fields are ignored, so FENCE.TSO decodes as legal too.
- DEC-3 (2026-10-08): Anything not exactly RV32I sets illegal, including reserved funct3 for branches, loads, stores and JALR. Nothing falls through to a silent NOP. Recorded in [adr/0005](../../../docs/adr/0005-control_unit-strict-decode.md).
- DEC-4 (2026-10-15): A final override block clears all state-changing controls when illegal is set, so individual arms do not need to remember to do it. Recorded in [adr/0005](../../../docs/adr/0005-control_unit-strict-decode.md).
- DEC-5 (2026-10-19): Unknown instr[1:0] values are not checked separately because every legal opcode constant already ends in 11.
- DEC-6 (2026-10-30): Don't-care outputs such as wb_sel for stores are left at their defaults and not set to 'x, trading a few LUTs for X-free simulation.
- DEC-7 (2026-11-07): SYSTEM decoding compares only funct12, to keep the term small; rd and rs1 are ignored for ECALL and EBREAK.
- DEC-8 (2026-11-14): Supersedes DEC-7 after control_unit/RTL-3: ECALL and EBREAK now require rd = 0, rs1 = 0 and funct3 = 0, matching the encoding exactly.
- DEC-9 (2026-11-20): alu_op is derived from funct3 by a shared funct3_op wire used by both OP and OP_IMM, with the SUB and SRA overrides applied per arm.
- DEC-10 (2026-11-27): illegal does not clear ecall or ebreak; those two are only ever set from an exact match, and core's priority chain orders illegal above them anyway.
- DEC-11 (2026-12-03): imm_type defaults to IMM_I for every opcode that ignores the immediate. imm_gen/DEC-4 depends on this never being an out-of-range code.
- DEC-12 (2026-12-12): One-hot alu_op was tried to thin the ALU result mux and dropped: it changes a shared package type for a gain of 0.05 ns. Binary encoding stays.
