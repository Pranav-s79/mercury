# Launch agents lean, cap context with the CLI's own compaction

Status: accepted, Dec 21 2026. No model was called. The measuring scripts are in git history (commit 6120477, `ideas/context/`); `tests/test_cli.py` still checks the launch.

## Context
Measured on 3 past sessions, an agent carries about 55K tokens before it starts and gains about 2.4K per call.
At current prices (cache read 0.05x, 1 h write 2x, output 5x) old context costs as much as new context: 37% each.
The pinned prompt prefix is only about 500 tokens for T1 and capped near 3K, so prefix caching across runs is not a real lever.

## Options
1. **Lean launch:** six tools, no skills, no MCP servers, project settings only.
2. **`--bare`:** smallest by far (4K characters), but it drops CLAUDE.md, needs an API key and skips the subscription login.
3. **Our own handoff loop:** stop at a limit, write a handoff, start a fresh agent.
4. **The CLI's compaction, set lower.**

## Decision
1 and 4. Option 1 cuts the first request from 124K to 52K characters. The model puts a 55K to 12K token start at 15 to 19% less cost over 80 calls.
Compaction is set to trigger near 120K tokens, confirmed on the pinned CLI against a stub API.

Option 3 is rejected. In the model, for runs of 40 to 80 calls it saves 6% at best with 4 re-orientation calls, and with 8 it
costs up to 22% more at limits of 80K and above. At 160 calls it saves 11 to 22%, but no role's turn cap goes past 80.
A 60K limit loses at every role's turn cap once re-orientation takes 4 calls.

Cache lifetime is set per role: 5 min where tools are fast, 1 h for verif, synth, pd and integrator, where one expiry costs more than the cheaper writes save.

## Consequences
- The same change fixed a blocker: `acceptEdits` does not cover `make`, so no Claude agent could have run a single target.
- To confirm on real runs: re-orientation cost, real growth per call, and Codex compaction (its keys are accepted, the effect is untested).
