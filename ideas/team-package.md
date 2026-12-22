# Turning this into a package a chip team can use

Status: step 1 is built and tried on one block ([trial.md](trial.md)), except the one-line install; the rest is a plan. From three research passes on Dec 21; "guess" marks our own judgement. Sources were partly read as search summaries.

## How it would look for a member
```
uv tool install <this repo>     # once per person
agentflow init                  # in their own project repo
agentflow next / go / approve   # same commands as today
```

## What lives where

| Where | What | Why |
| --- | --- | --- |
| Installed tool | scripts, checks, default role prompts, EDA image versions | upgrades without merging into every repo |
| Project repo | `designs/`, decisions, issues, approvals, block settings, required tool version | the team shares and reviews it |
| Each person's machine | which workers they have, keys, personal budget | people have different subscriptions; a repo must never supply a command to run |

Not chosen: copying the scripts in from a template or a git submodule, because both put our code in every project's history.

## Several people at once

| Problem | Plan |
| --- | --- |
| Two people both write `DEC-7` | one file per entry, with a date and random id. Today's numbered lists would clash |
| Two people start the same block | claim it by pushing a small marker to the shared repo; it shows who and since when |
| Someone changes a contract others use | the change needs the neighbouring owners' approval; dependent blocks become due |
| A committed "pass" can't be trusted | CI reruns the checks on every pull request |
| Someone leaves | an owner and a backup per block; decisions stay in the repo |

## Control for the lead
- Proposed default: stop after architecture until the lead releases a block. Never automatic: signing the contract, waivers, tapeout.
- Add a short test plan the lead approves together with the architecture. OpenTitan reviews the test plan before its first verification milestone.
- Budgets at three levels: block (built), person, project.
- One-subscription users: today verification refuses to run without a second model family. Built: `independence` in `agentflow.toml`.

## Tokens
- Try several cheap versions and let the checks pick. One study went from 61.5% to 69.9% with 5 tries, but every try costs tokens.
- Stop when the same error comes back twice. General coding studies see repairs lose most of their value after 2 or 3 rounds.
- Show the RTL agent a short trace around the first wrong signal. Strong results in one paper, but at about 13 times the tokens.
- Local models: read the real context size before sending, because some servers cut long prompts silently.

## Safety
- Opening a project must not run its commands. Ask once per person, and again when those files change.
- Agents get no push rights. Pull requests, issues and docs can carry instructions meant to trick them.
- Hidden tests go in a separate private repo that only CI can use. A deny rule is not real isolation.

## Build order
1. (built) Separate the tool from the project folder, `init`, and per-person worker settings. Everything else depends on this.
2. One file per decision and issue, claims, owner and backup.
3. Test plan stage, release per block, contract-change approvals.
4. CI checks, then the token ideas, tested one at a time.
5. Pilot: two people, two connected blocks, one contract change halfway.

## Sources
[uv tools](https://docs.astral.sh/uv/concepts/tools/) · [towncrier](https://towncrier.readthedocs.io/en/stable/tutorial.html) · [git push](https://git-scm.com/docs/git-push) · [CODEOWNERS](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) ·
[OpenTitan stages](https://opentitan.org/book/doc/project_governance/development_stages.html) and [checklist](https://opentitan.org/book/doc/project_governance/checklist/index.html) · [AutoChip](https://arxiv.org/html/2411.11856v3) · [VerilogCoder](https://arxiv.org/html/2408.08927v2) · [repair decay](https://arxiv.org/abs/2506.18403) ·
[prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) · [repo config attack](https://research.checkpoint.com/2026/rce-and-api-token-exfiltration-through-claude-code-project-files-cve-2025-59536/)
