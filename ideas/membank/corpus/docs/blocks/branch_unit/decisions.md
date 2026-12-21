# branch_unit decisions

- DEC-1 (2026-10-03): Branch comparisons are done locally with their own comparators; the ALU is not borrowed, which keeps op selection free of any branch case.
- DEC-2 (2026-10-11): The three base relations eq, lt and ltu are computed once and the other three results are their inverses. No separate greater-than logic.
- DEC-3 (2026-10-22): funct3 values 010 and 011 give taken = 0 here. Raising the trap is control_unit's job (control_unit/DEC-3), so the unit carries no illegal output.
- DEC-4 (2026-11-06): taken is qualified by branch inside this module rather than in next_pc, so a non-branch with a matching funct3 can never redirect.
- DEC-5 (2026-11-19): To shorten the path into next_pc, lt and ltu are derived from one 33-bit subtractor with operands extended by sign or zero according to funct3[1].
- DEC-6 (2026-12-04): Replaces DEC-5: the shared subtractor added a mux in front of the carry chain and lost 0.3 ns, so we are back to two independent comparators. Area cost of 38 cells is accepted.
