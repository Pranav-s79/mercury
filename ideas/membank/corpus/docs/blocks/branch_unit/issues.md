# branch_unit issues

- RTL-1 [fixed] (2026-10-12): BGE returned 0 for equal operands: it had been coded as gt instead of the inverse of lt.
- VERIF-1 [fixed] (2026-10-29): The testbench never drove branch = 0 with funct3 = 000 and equal registers, so the qualification was untested.
- RTL-2 [fixed] (2026-11-24): After the shared subtractor change, BLTU with rs1_data = 1 and rs2_data = 0x8000_0000 reported not taken. Zero extension was keyed on the wrong funct3 bit.
- VERIF-2 [open] (2026-12-06): Formal cover for F3_BGEU with rs1 = rs2 = 0 returns inconclusive at depth 1 under the sby config in 20261206T083000Z-formal-branch_unit-7ad0.
- PD-1 [wontfix] (2026-12-13): eq is a 32-bit XOR reduce and places far from the comparators; routing is 58 percent of the 5.1 ns path.
- SPEC-1 [wontfix] (2026-12-14): Request for a separate illegal-funct3 output was declined, see branch_unit/DEC-3.
