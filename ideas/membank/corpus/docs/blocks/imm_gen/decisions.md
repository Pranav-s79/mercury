# imm_gen decisions

- DEC-1 (2026-10-03): The immediate is a five-way mux of rewired instruction bits. There is no adder and no shifter in this block.
- DEC-2 (2026-10-10): Sign extension always copies instr[31]; each format replicates it itself instead of a shared sign wire being passed around.
- DEC-3 (2026-10-25): The format select comes from control_unit as imm_type_e; imm_gen does not look at the opcode on its own.
- DEC-4 (2026-11-09): Unreachable imm_type codes 5 to 7 return zero. A don't-care would save about 12 cells but made the public testbench print unknowns.
- DEC-5 (2026-12-05): Amends DEC-1: the I and S arms now share the upper 20 bits through one wire because the synthesis netlist had duplicated that fanout buffer tree.
