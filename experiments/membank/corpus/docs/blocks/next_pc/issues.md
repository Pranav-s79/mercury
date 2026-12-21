# next_pc issues

- RTL-1 [fixed] (2026-10-16): JALR cleared bit 0 of pc+imm instead of the ALU sum, so jalr ra, 1(t0) trapped.
- RTL-2 [fixed] (2026-11-04): An untaken BNE with offset 6 raised cause 0 at pc 0x0000_0044 although execution should fall through.
- VERIF-1 [fixed] (2026-11-06): No test for a taken backward branch crossing address zero; wraparound is now checked.
- VERIF-2 [open] (2026-12-10): Formal proof that next_pc[1:0] = 0 whenever target_misaligned = 0 needs an assumption that pc is aligned, which nothing currently asserts.
- PD-1 [open] (2026-12-14): pc+imm carry chain followed by the redirect mux is 6.2 ns; branch_taken arrives last and dominates in core.
- SPEC-1 [open] (2026-12-18): Is target meaningful when redirect is 0? Contract calls it redirect target but it shows pc+imm.
- RTL-3 [wontfix] (2026-12-19): Width warning on pc + 32'd4 overflow; wraparound is the intended behaviour.
