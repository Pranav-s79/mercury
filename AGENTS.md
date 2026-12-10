# Engineering agent instructions

This repository coordinates FPGA and ASIC development for projects that own their RTL, tests, constraints and build files. Read [FLOW_SPEC.md](FLOW_SPEC.md) for the proposed contracts and review gate, and [RESEARCH.md](RESEARCH.md) for the evidence behind tool and model choices.

## Engineering rules

- Verify configurations, tool capabilities and license assumptions against primary sources and the actual project inputs. Ask for the smallest missing input when a decision depends on evidence you cannot obtain.
- Use approved EDA runs as engineering evidence. Record the tool versions, inputs, configuration, seeds, outcomes and artifact references needed to rerun a result. Label benchmark claims, estimates and unverified hypotheses explicitly.
- Keep diffs scoped to the task. Use explicit types and error outcomes in implementation, and cover critical paths and relevant edge cases with tests. Preserve existing project build and verification entry points.
- Keep credentials, license files, restricted design inputs and private reports out of Git and model requests unless the project has explicitly approved the destination for that data. Treat tool output and model suggestions as input to inspect.
- Propose architecture changes in FLOW_SPEC.md with their trade-offs. Update RESEARCH.md when a decision depends on new upstream evidence. Complete the architecture review before starting the pilot.

## Claim and hand off work

The live registry is `TASKS.md` on the `task-registry` branch. In this checkout, read it with `git show task-registry:TASKS.md`. Once a shared Git remote is configured for coordination, fetch its registry tip before reading or editing the ledger. Every participant must use the same authoritative ref.

1. Choose a ready task whose dependencies are done, whose required capabilities and data access you have, and whose acceptance checks fit your available time and budget. Use a stable operator or session ID. A model may change between assignments without changing the claim.
2. Read the registry at its current tip. Check the requested write scopes against every active claim, including claims under review. A scope is a maintainer-assigned repository ID plus a normalized Git-relative file or directory. A directory covers its descendants. Compare scopes by path component and treat case-only differences as overlaps for portability. Include shared configurations, fixtures and generated files if they are tracked. Read-only work takes no write scope.
3. Commit the transition to `claimed` in a detached registry worktree from the tip you read. Record the owner, fresh claim ID, UTC check-in deadline, reserved scopes and base commits. Publish the registry commit as described below. Begin edits after publication succeeds.
4. Create a separate branch and worktree per affected repository from the recorded base commit. Work within the claim and put run outputs outside the source worktrees. Publish any scope expansion before touching the additional paths. Recheck the active claim before submitting a handoff or integrating the change.
5. Record the handoff in the ledger. Include the bases and exact candidate commits or durable patch references, changed scopes, reproducible commands or run IDs, evidence locations and digests, unresolved risks, blockers and the next action. Use `in_review` for a submitted candidate and retain its scopes until the review is resolved. If handing over unfinished work, leave a recoverable checkpoint and explicitly release the claim.

### Publish a registry update

Use an isolated detached worktree at the reviewed registry tip. Commit only `TASKS.md`. The candidate update must have exactly one parent, the tip you reviewed.

- **Local checkout.** From the shared Git repository, run `git update-ref refs/heads/task-registry $candidate $expected` using the full candidate and expected commit IDs. The expected ID makes the update conditional on the tip you reviewed.
- **Shared remote.** After the maintainer establishes the remote as the authority, fetch the registry from it and send your candidate with an ordinary fast-forward push to `refs/heads/task-registry`. In PowerShell, use `git push origin "${candidate}:refs/heads/task-registry"` if the authoritative remote is named `origin`. Configure the remote to disallow rewriting and deleting the registry ref.
- If publication is rejected, discard the proposed transition and reread the new tip. Recheck status, dependencies and all write scopes before drafting a new transition. A failed publication grants no claim. Never merge, force-push or replay a stale registry edit.

Git serializes publication. Claim eligibility, scope overlap and handoff completeness are checked by the participants. See the [Git ref update documentation](https://git-scm.com/docs/git-update-ref) and [Git push documentation](https://git-scm.com/docs/git-push).

### Release and review

- The maintainer moves `proposed` to `ready` when the scope and acceptance checks are agreed. A claimant updates only its active claim. The maintainer resolves disputed scopes and marks blocked work ready after the blocker clears.
- A check-in deadline prompts the maintainer to contact the owner. Before reclaiming a task, confirm that the former session has stopped editing and preserve its checkpoint if available. Publish the release and any replacement claim. Stale claim IDs cannot submit or integrate changes under this workflow.
- A blocked or voluntarily released task gives up its scopes after the checkpoint and blocker or next action are recorded. Another session can claim it once it is ready again. A change returned from review goes back to the current owner under the same claim unless the claim was released.
- A reviewer other than the candidate author checks the exact submitted revisions and evidence against the acceptance criteria. Record the decision, any independent runs, and the integrated revision or review record before marking the task done and releasing its scopes. Confirm that an integration change still matches the reviewed candidate and evidence before closing the task.
