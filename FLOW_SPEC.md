# FPGA and ASIC engineering flow

**Proposed for architecture review on 2026-12-10.**

## First decision

Build a thin execution and evidence layer around project-owned commands. After review, run one external Verilog or SystemVerilog block through Verilator lint, the project's existing simulation suite (using cocotb with Verilator if it needs one), and Yosys synthesis with its paired ABC. Use an explicitly selected SystemVerilog frontend if the project requires it. The same invocation must work for a human or CI without a model credential.

The first implementation needs a project profile reader, a local runner and a result writer. The Git registry in [AGENTS.md](AGENTS.md) already covers shared human and agent work. Existing project build systems keep source discovery, dependency resolution, and tool setup. Adopt the existing project command first, including FuseSoC, Vivado, OpenROAD Flow Scripts or SiliconCompiler when the project already uses it. See [RESEARCH.md](RESEARCH.md) for the shortlist and adoption conditions.

## Project profile

Use a versioned TOML profile with a small, explicitly validated contract. A profile may live in an external project or beside the infrastructure if that project cannot add files. The caller supplies the checkout root and profile path at invocation. Resolve project sources and entry points relative to the checkout root. Resolve profile-owned files relative to the profile. Keep existing RTL, build files, testbenches and constraints in place.

| Field group | Minimum information |
| --- | --- |
| Identity | Profile version, project ID, named target, top module when a stage needs it, and the project and infrastructure revisions used for the run. Revisions are resolved at execution. |
| Inputs | Project-native target and entry point, ordered source manifests or tool-exported input lists, and any relevant include paths, defines, parameters, tests, constraints and dependencies the native flow uses. Use references to existing manifests when available. |
| Stage | Stage ID, adapter or approved entry point, argument vector and working-directory policy, required tools with version probes and pins, expected evidence artifacts, and reviewed pass criteria. A bespoke stage supplies only the extra settings it needs. |
| Target context | Architecture parameters and workload where measured. Device and speed grade for FPGA implementation. PDK, libraries, process/voltage/temperature corner and constraint set for physical ASIC measurements. Resolve data on the execution host. |
| Resource and data policy | Required wall-clock limit, bounded attempt count, concurrency and tool threads, and optional memory, artifact and model-use caps supported by the host. Explicit rules for artifact retention and permission to send data to providers. |

The initial format has a single profile with named targets and no inheritance. Validate fields, paths, versions and capabilities up front. Require clean, fixed source, configuration and test revisions for evidence used in review. Include ordered transitive manifests, initialized submodule revisions, generated inputs, tool scripts and external assets in the resolved input record. A native flow with opaque inputs can be run diagnostically; evidence used for comparison needs a pinned dependency closure or a digestible staged input bundle. Store environment-specific paths and secret values outside versioned profiles.

## Execution boundary

Use one local CLI operation, `run`, accepting the checkout root, profile path, target, stage and output location. It returns the result reference and exits successfully only on an engineering pass. CI can apply its policy to specific non-passing outcomes using the result record. Use Python's standard library for the initial runner and profile parser. [Python TOML parser](https://docs.python.org/3/library/tomllib.html)

| Interface | Responsibility |
| --- | --- |
| Registry | Tracks intent, scope, dependency, ownership, acceptance and handoff. Task state gates changes. A tool run may also be invoked directly for research or CI. |
| Run request | Selects an immutable project snapshot, profile and target, stage, seed, working inputs and limits. The request may reference a task and parent run. Candidate edits and settings enter through the same reviewed profile or explicit experiment inputs. |
| Local runner | Validates prerequisites, stages pinned inputs, executes an approved argument vector, supervises the process tree, enforces available limits, preserves raw outputs and publishes the result. Each attempt has its own output directory. Source inputs are read-only to tool runs. Project-native scripts that write relative paths run on a disposable copy with the layout preserved. |
| Tool adapter | Uses existing simulator, synthesis, formal or vendor commands and interprets their documented output. Capture native structured reports when available and normalize only the fields needed for decisions. A successful exit alone cannot establish a passed check. |
| Agent or operator | Claims a task, proposes changes, selects the next allowed check using results and remaining budget, and prepares a handoff. A specialized framework may submit a candidate or request a stage via the same contract. Its self-reported verdict does not satisfy acceptance. |

Use a Linux execution host for the open-source pilot, reachable from Windows through a prepared WSL environment or Linux CI. Check tool versions, simulator compatibility and the filesystem before locking the first profile. Treat a vendor-supported Vivado host as a separate target environment. A local runner executes reviewed project scripts as code. For untrusted candidates or scripts, use a disposable isolation boundary with read-only inputs, scoped credentials and denied-by-default network egress. Raw logs, waveforms, counterexamples and attachments follow project retention and access rules.

An agent advertises capabilities, available execution environment, data access and availability. Example capabilities are RTL design, simulation, formal, FPGA implementation, physical design and independent review. Match these to the task each time. Use any approved general or specialized model, or a human. Keep model provider, revision or serving identifier, settings, and measured usage as optional proposal provenance. The tools and reviewer produce the acceptance evidence.

## Engineering result

Emit one versioned JSON record per attempt, alongside immutable raw logs and reports. Write it atomically when the attempt reaches a terminal outcome. An interrupted attempt with no terminal record cannot satisfy a gate. Reruns produce new records and may reference the original.

| Record group | Required content |
| --- | --- |
| Identity and lineage | Result format version, run ID, optional task ID, stage, project and target, infrastructure/candidate/base revisions as applicable and parent run IDs. |
| Reproduction | Resolved profile and input digests and references, tool, frontend and solver identities with versions or image digest, approved command and working directory expressed with relocatable paths, platform, seed, threads and relevant environment. Record requested versus effective limits. Omit secret values. |
| Outcome | `pass`, `fail`, `inconclusive`, `error` or `skipped` plus a reason and native tool status. Record exit code or signal if a process started. Time or engine limits that prevent a decision are inconclusive. A missing tool, launch or parsing error is an error. A stage intentionally omitted by the experiment is skipped. |
| Evidence | Applied criteria, test/property counts and the relevant domain, such as proof mode, covered depth or counterexample. Include typed metrics with units, measurement stage and context, plus wall time and any measured resource consumption. Unknown or unmeasured metrics stay absent. |
| Artifacts | Paths relative to the result bundle, or durable access-controlled references, with content digests. Retain the evidence used to make the verdict, such as test reports, logs, metric reports and counterexamples. |

Compare only results that measure the same objective under equivalent conditions, varying the declared experiment inputs. Hash the workload, verification inputs, constraints, libraries and tool settings to make deviations visible. Report cycle latency, throughput and resource counts for architectural comparisons with the workload, parameters and interface contract. Generic synthesis counts are structural estimates. FPGA utilization and timing depend on device, constraints and implementation stage. ASIC slack, area and power estimates depend on flow stage, library/corner and, for power, the activity model. Preserve the measurement provenance so these quantities cannot be mixed accidentally.

## Adaptive checks and independent acceptance

1. Define the behavior, baseline, allowed changes, test oracle, target and measurable objectives before running an experiment. Compare against the same baseline evidence or rerun it in the same context.
2. Start with cheap lint and focused simulation. Use a fixed seed list and test selection for the acceptance baseline. Spend more on diagnostics, randomized regressions, properties or equivalence as the task warrants. Record escalations and keep the tests, expected results and reference design outside the candidate's control unless changing them is part of the reviewed task.
3. For optimization, rank a bounded set of candidates using synthesis or an agreed architectural metric after functional checks. Advance only eligible candidates to device implementation or post-route measurement. Stop when the configured limits are exhausted, the goal is met, or the agreed improvement criterion no longer justifies another attempt. Record discarded attempts with their outcomes and costs.
4. A reviewer who did not author the candidate reruns the required checks from the exact submitted revisions in a fresh run directory. Review changed properties, assumptions, black boxes, reset, constraints, and acceptance data when they affect the verdict. Distinguish a bounded formal check from a proof, and check reachability of relevant behaviors when vacuous success is possible. For formal or optimization claims, use a separate oracle, additional property checks or equivalence as appropriate to the stated behavior. A replay of the same check establishes repeatability only.

The runner enforces per-attempt wall time and applies the configured thread limit through supported tool or host controls. The pilot experiment owner checks the total attempt and time budget before starting each serial run. Retries consume that budget and preserve previous evidence. Memory ceilings require host support. Model-based experiments add explicit token or spend limits and record actual usage when available. Choose finite limits from measured project runtimes. Add caching or parallel trials only when measurements show a bottleneck.

## Review and pilot

| Gate | Decision or evidence needed |
| --- | --- |
| Architecture review | Accept or revise the profile/runner boundary, Git coordination workflow and first pilot scope. Confirm a project owner, an external block and the source and test entry points. |
| Pilot | Run lint, the independent functional check and synthesis for a known baseline through an external checkout. Include one deliberate behavioral regression that fails the check, a missing prerequisite, and a timed-out attempt. Verify that run outputs stay outside source, hashes and provenance survive a different checkout path, and the reviewer can rerun the baseline. |
| Reuse check | Try one existing project-native entry point and record the integration effort, tool time and any duplicated metadata. Introduce a FuseSoC/Edalize or SiliconCompiler adapter only if a real second project shows repeatable duplication. |
| Follow-on verification | Add SymbiYosys when a property or coverage question needs it, and EQY when a same-behavior transformation needs equivalence evidence. Validate tool support for the project's exact HDL and assertions. |
| Follow-on implementation | Add one physical target when a metric requires it. Use project-owned Vivado Tcl for an AMD FPGA or OpenROAD Flow Scripts for an ASIC with an approved PDK. Establish a reproducible physical baseline before adopting an autotuner. |

Open decisions are the pilot project and host, actual stack pins, thresholds and test oracle, artifact retention and access, repository license, and the first physical target. The initial registry uses one serialized Git branch and manual validation. Reconsider automated claim validation or a service if measured concurrent editing overhead justifies it. Defer a generic DAG scheduler, database, custom HDL build system, persistent agent memory, and mandatory model integration.
