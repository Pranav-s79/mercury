# Two different agents for the RTL and the tests

Status: built (`flow/dispatch.py`, `independent_of` and `hides` in the role files).

## Question
One agent must not write both the RTL and its tests: it would test what it built, not what was asked. Is a second agent enough, or must it be a different model?

## What the research says
Read as search summaries, not full papers.

| Finding | Source |
| --- | --- |
| Tests written after seeing faulty code caught 14% of bugs; written independently, 25% | [2607.05139](https://arxiv.org/pdf/2607.05139) |
| Generated tests were right 80% of the time next to correct code, 57% next to wrong code | [2409.09464](https://arxiv.org/abs/2409.09464) |
| AutoBench keeps the design away from the agent writing its testbench | [2407.03891](https://arxiv.org/pdf/2407.03891) |
| AgentCoder has a separate test writer that does not see the code | [2312.13010](https://arxiv.org/html/2312.13010v3) |

Not found: a study of how often two agents on the same model make the same mistake in RTL.

## Decision
- Two fresh agents, always. Neither sees the other's files: they are moved out of the way while the other one works.
- A different model family is preferred. The same one is accepted, and the run says so. A team can insist: `independence = "family"` in `agentflow.toml`.
- Both work from the signed contract. The test writer also gets the reference model; the RTL writer is not pointed at it.
- When a test fails, a third agent sorts out whose fault it is before the RTL is touched.

## Limits
- Both agents read the same contract, so a mistake in it passes. That is why a person signs it, with every reading of an unclear line listed.
- Hiding stops accidents. An agent set on cheating could look in `runs/`.
