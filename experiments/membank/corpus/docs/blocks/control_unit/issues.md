# control_unit issues

- RTL-1 [fixed] (2026-10-09): SRAI decoded as SRLI because funct7 was compared before alu_op was overridden.
- RTL-2 [fixed] (2026-10-17): SLLI with shamt[5] = 1 was accepted. funct7 must be exactly 0000000.
- RTL-3 [fixed] (2026-11-12): Encoding 0x000000F3 (ECALL with rd = x1) was treated as ECALL and halted with cause 11 instead of 2. Found by riscv fuzz run 20261112T191500Z-gate2-core-0c5e.
- VERIF-1 [fixed] (2026-11-16): Illegal-encoding test only tried whole bad opcodes, none with a valid opcode and bad funct7.
- SPEC-1 [fixed] (2026-11-21): Spec was silent on FENCE.I; it is now listed as illegal (no Zifencei).
- RTL-4 [open] (2026-12-01): funct7 is compared four separate times; the decode cone reaches 190 cells against a 260 budget and grows with each fix.
- VERIF-2 [wontfix] (2026-12-08): Exhaustive opcode x funct3 x funct7 sweep takes 11 minutes and is skipped in gate1, so gate1 does not actually prove decode completeness.
- PD-1 [open] (2026-12-12): illegal fans out to 9 sinks in core and is the latest-arriving term into commit (core/PD-2).
- VERIF-3 [fixed] (2026-12-13): Assertion on reg_write low during illegal was vacuous: the antecedent never fired in 20261213T071000Z-formal-control_unit-e210.
- RTL-5 [wontfix] (2026-12-15): Yosys reports wb_sel as partially constant for stores; harmless, kept for control_unit/DEC-6.
- SPEC-2 [open] (2026-12-19): Contract does not state the value of imm_type when illegal = 1, although imm_gen still receives it.
