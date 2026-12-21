# alu decisions

- DEC-1 (2026-10-02): All ten operations are computed in parallel and picked by one case mux on op. Hand-shared carry chains were rejected because the first netlist was already under the cell budget.
- DEC-2 (2026-10-05): Shift distance comes from b[4:0] only, so SLL by 33 behaves as SLL by 1. This is what the ISA asks and verif must not treat it as a bug.
- DEC-3 (2026-10-09): SUB reuses the ADD carry chain by inverting b and setting carry-in, written out by hand in RTL to force one adder.
- DEC-4 (2026-10-20): Supersedes DEC-3: the hand-built add/sub came out 41 cells larger than letting Yosys infer it from plain a - b, so we went back to the two plain operators.
- DEC-5 (2026-10-28): SLT and SLTU keep their own comparators instead of reading the subtractor's sign and carry. See adr/0001 for the measurement.
- DEC-6 (2026-11-04): The default arm of the case drives 32'h0 and not 'x, so that an unused op encoding can never leak unknowns into the data address seen by lsu.
- DEC-7 (2026-11-12): Right shifts are built as a single funnel shifter shared by SRL and SRA, with the fill bit chosen by op.
- DEC-8 (2026-11-21): Do not gate operands with an enable to save switching power. The mux it adds sits on the longest path, core/DEC-6 counts every level there.
- DEC-9 (2026-12-01): Amends DEC-7: the funnel shifter is kept but SLL no longer goes through it by bit reversal; the reversal layers cost 0.4 ns on the load address path (core/PD-1).
- DEC-10 (2026-12-10): No flags output (zero, carry) will be added. branch_unit compares for itself and nothing else consumes flags.
