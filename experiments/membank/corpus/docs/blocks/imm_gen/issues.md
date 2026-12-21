# imm_gen issues

- RTL-1 [fixed] (2026-10-14): B immediate had instr[7] and instr[8] swapped in position; BEQ with offset +2048 jumped to +16.
- VERIF-1 [fixed] (2026-11-11): Reference model sign-extended U-type from instr[31] twice and masked the RTL; rewritten from the ISA table.
- PD-1 [open] (2026-12-04): imm[31:20] has fanout 14 from instr[31]; the placer splits it and adds 0.6 ns in run 20261204T160000Z-pd-imm_gen-2a19.
- VERIF-2 [fixed] (2026-12-17): No check that imm[0] is 0 for J-type when instr[20] is 1.
