# alu issues

- SPEC-1 [fixed] (2026-10-04): Spec text did not say whether SLT writes a full word. Clarified: result is 32'd1 or 32'd0.
- RTL-1 [fixed] (2026-10-18): SRA filled with zeros for negative a because the $signed cast was lost inside a ternary; a = 0x8000_0000 shifted by 4 gave 0x0800_0000.
- VERIF-1 [fixed] (2026-10-26): Coverage showed op codes 10 to 15 never driven; added a directed loop.
- RTL-2 [wontfix] (2026-11-06): Lint warns about incomplete enum case in the result mux. The default arm is intentional per alu/DEC-6.
- PD-1 [open] (2026-11-25): Worst block path is b[2] through the right shifter to result[0], 6.9 ns of 8.0, run 20261125T141200Z-pd-alu-9c02.
- VERIF-2 [fixed] (2026-11-27): Scoreboard computed SRA with Python's unsigned shift and flagged 212 false mismatches in 20261127T090300Z-gate1-alu-1b77.
- RTL-3 [open] (2026-12-03): abc splits the adder and subtractor differently between runs; cell count moves between 781 and 846 with no source change.
- VERIF-3 [fixed] (2026-12-09): Mutation run 20261209T113000Z-mutate-alu-44de left 3 survivors, all in the SLTU arm; no test uses a = 0xFFFF_FFFF with b = 0.
- PD-2 [open] (2026-12-18): Hold margin on result is only 0.02 ns in the flattened core netlist.
