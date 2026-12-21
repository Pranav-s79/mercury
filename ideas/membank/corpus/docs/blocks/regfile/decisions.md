# regfile decisions

- DEC-1 (2026-10-02): Thirty-two entry array with two combinational read ports and one clocked write port, written so Vivado can map it to LUT RAM.
- DEC-2 (2026-10-05): The registers have a synchronous reset that clears all 32 entries, to make simulation and hardware start identically.
- DEC-3 (2026-10-12): Supersedes DEC-2: the reset forced 1024 flip-flops and no LUT RAM inference. The reset is gone and an initial block zeroes the array instead (adr/0003).
- DEC-4 (2026-10-14): x0 is protected twice: writes to address 0 are dropped and reads of address 0 return zero from a mux.
- DEC-5 (2026-10-23): No write-first bypass. A single-cycle core needs the old value during the writing instruction, for example in addi x5, x5, 1.
- DEC-6 (2026-11-02): we arrives already qualified by commit from core; the file has no knowledge of traps (core/DEC-5).
- DEC-7 (2026-11-15): For ASIC-style synthesis runs the array is allowed to become flops; we budget max_cells for that case and do not instantiate a memory macro.
- DEC-8 (2026-11-26): Amends DEC-4: the write-side x0 check was dropped to save the 5-bit comparator, relying on the read mux alone.
- DEC-9 (2026-12-07): Reverses DEC-8. With writes to entry 0 allowed, a gate-level sim read an unknown after reset release through a mis-decoded address, so the write guard is back.
- DEC-10 (2026-12-15): Read address decode is left to the tool; a hand-banked 4x8 structure gave worse slack on both ports.
