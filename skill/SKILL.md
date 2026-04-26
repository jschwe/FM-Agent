---
name: fm-agent
description: Generate behavioral specs and identify spec-violation bugs in a project source tree using a deterministic call-graph layering plus per-layer behavioral-spec generation. Trigger when the user runs /fm-agent <proj_dir> or asks to "verify the specs", "find logic bugs in <crate>", or "run fm-agent on <dir>".
allowed-tools: Read, Write, Edit, Bash, Agent
---

# fm-agent

## Inputs

The skill is invoked as `/fm-agent <proj_dir>`. Parse `$ARGUMENTS` to extract:

- `<proj_dir>` (positional, required) — path to the project source tree to analyze.
- `--workers N` (optional, default `10`) — maximum parallel batch subagents in Stage 5.
- `--phases <comma-separated phase numbers>` (optional, default: all) — restricts Stage 5 to specific phase numbers from `phases.json` (e.g. `--phases 1,3`).

Resolve `<proj_dir>` to an absolute path. Before doing anything else:

1. If the path does not exist or is not a directory: abort with `[fm-agent] ERROR: <proj_dir> does not exist or is not a directory.`
2. Verify the tree contains at least one source file whose extension is a key in `~/.claude/skills/fm-agent/tools/extract.py`'s `EXT_TO_LANG` map (currently: `cpp cc cxx c h hpp py go rs java ts tsx js jsx cu cuh ets`). Use `find <proj_dir> -type f -regex '.*\.\(cpp\|cc\|cxx\|c\|h\|hpp\|py\|go\|rs\|java\|tsx\|ts\|jsx\|js\|cuh\|cu\|ets\)$' -not -path '*/fm_agent/*' | head -1`. If empty, abort with `[fm-agent] ERROR: no supported source files found under <proj_dir>.`

Parse `--workers` into an integer `WORKERS` (default 10). Parse `--phases` into a Python-style set of integers `PHASES_FILTER` (default: empty set means "all phases").

## Preflight

Before any work, run the preflight check to ensure required external tools are installed:

```
python3 ~/.claude/skills/fm-agent/tools/preflight.py
```

If exit ≠ 0, surface the missing-dependency message to the user and abort. `cargo` is reported as an advisory rather than a hard requirement — its absence only affects Stage 7 probe execution on Rust projects.

## Workspace and resume contract

Define the workspace root as a shell variable used throughout this skill:

```
WORK_DIR=<proj_dir>/fm_agent
```

Resume contract:

- If `${WORK_DIR}/phases.json` already exists: do **NOT** delete the workspace. Print `[fm-agent] Resuming from existing fm_agent/ (delete fm_agent/ manually for a fresh run).` and **skip Stage 2** entirely. Stage 3, 4, 5 are still run; their per-item idempotency takes care of work already done.
- If `${WORK_DIR}/phases.json` does not exist: create `${WORK_DIR}/` with `mkdir -p ${WORK_DIR}` and run all stages.

Per-function resume (Stage 5): the helper `is_file_ready(path)` in `~/.claude/skills/fm-agent/tools/file_utils.py` returns `True` iff the file contains at least 2 occurrences of `[SPEC]` AND at least 2 occurrences of `[INFO]`. Stage 5 uses this (via `pending_batches.py`) to skip already-specced functions across runs.

Path-confinement rule (mandatory):

- Every Write tool call inside any Stage MUST target a path under `${WORK_DIR}` or one of the documented log files (`${WORK_DIR}/fm_agent.log`).
- Specs are written into `${WORK_DIR}/extracted_functions/...`, NOT the original project source.
- The skill MUST NOT modify any file under `<proj_dir>` outside of `${WORK_DIR}/`. If you find yourself about to Write to a path that is not under `${WORK_DIR}`, stop and re-read this section.

## Stage 1 — Project init

FM-Agent's original Stage 1 ran `opencode run --command init` to generate an `AGENTS.md`. The skill skips this entirely — the runtime agent (Claude executing the skill) is already the agent. No action; proceed directly to Stage 2 (or to Stage 3 on resume).

## Stage 2 — Codebase setup

**Skipped on resume:** if `${WORK_DIR}/phases.json` already exists, do not run Stage 2; jump to Stage 3.

Otherwise:

1. Create the workspace scaffolding:

   ```
   mkdir -p ${WORK_DIR}/spec_prompts/domain_context
   ```

2. Read `~/.claude/skills/fm-agent/resources/setup_extract.md` and follow it as your operating procedure for codebase analysis. That file is authoritative for the schema, field rules, and exclusions.

3. Produce these output files (in this order):

   - `${WORK_DIR}/phases.json`
   - `${WORK_DIR}/spec_prompts/domain_context/engine_overview.txt`
   - `${WORK_DIR}/spec_prompts/domain_context/phase_NN_types.txt` — one per phase declared in `phases.json` (zero-padded two-digit phase number).

4. After `phases.json` is written, deduplicate any source file that accidentally landed in more than one phase, and renumber:

   ```
   python3 ~/.claude/skills/fm-agent/tools/dedupe_phases.py ${WORK_DIR}
   ```

5. Validate `phases.json` is valid JSON containing at least one phase with at least one module with at least one source file. If validation fails, abort with `[fm-agent] ERROR: Stage 2 produced an invalid phases.json. Inspect ${WORK_DIR}/phases.json.`

6. **Acceptance gate.** Before proceeding to Stage 3, both of these must succeed:

   ```
   [ -f ${WORK_DIR}/phases.json ] && jq -e '.phases | length >= 1' ${WORK_DIR}/phases.json
   ```

   If the gate fails, do not advance. Print the failure and stop.

## Stage 3 — Function extraction

Run extraction in one Bash call:

```
python3 ~/.claude/skills/fm-agent/tools/extract.py --proj-dir <proj_dir> --work-dir ${WORK_DIR} --verbose >> ${WORK_DIR}/fm_agent.log 2>&1
```

Note: do **not** pass `--force`. Without `--force`, the extractor preserves files that already start with the `[SPEC]` marker, giving the per-function resume behavior. Existing specced files are kept untouched.

After extraction, verify:

```
[ -d ${WORK_DIR}/extracted_functions ] && find ${WORK_DIR}/extracted_functions -type f -name '*.*' | head -1
```

If `${WORK_DIR}/extracted_functions/` does not exist or contains no files, abort with:

```
[fm-agent] ERROR: extracted_functions/ is empty after Stage 3. The source-file paths in ${WORK_DIR}/phases.json are likely wrong (e.g. include a leading project-name directory or point outside <proj_dir>). Re-run after fixing phases.json or delete ${WORK_DIR}/ and re-run for a clean Stage 2.
```

## Stage 4 — Topdown layers

Run the layer generator:

   ```
   python3 ~/.claude/skills/fm-agent/tools/generate_topdown_layers.py ${WORK_DIR} >> ${WORK_DIR}/fm_agent.log 2>&1
   ```

After running, verify there is at least one phase layer file:

```
ls ${WORK_DIR}/spec_prompts/phase_*_topdown_layers.json | head -1
```

If no `phase_NN_topdown_layers.json` files exist, abort with `[fm-agent] ERROR: Stage 4 produced no topdown layer JSON. See ${WORK_DIR}/fm_agent.log.`

## Stage 5 — Spec generation (per phase, per layer)

This stage walks every (phase, layer) pair, generates a manifest of per-function batches, and dispatches per-batch subagents in parallel. It is the longest stage and the only one that uses the Agent tool.

### Outer loop

Read `${WORK_DIR}/phases.json` once. Then:

```
for phase in sorted(phases_data["phases"], key=lambda p: p["phase"]):
    if PHASES_FILTER and phase["phase"] not in PHASES_FILTER:
        continue
    layers_json = ${WORK_DIR}/spec_prompts/phase_<NN>_topdown_layers.json   # NN = zero-padded phase number
    total_layers = json.load(layers_json)["total_layers"]
    for layer_idx in range(total_layers):
        process_layer(phase["phase"], layer_idx)
```

Where `<NN>` is the phase number zero-padded to two digits (e.g. phase 3 -> `phase_03_topdown_layers.json`).

### Per-layer processing

For each `(phase_num, layer_idx)`:

1. Generate batch prompts for this single layer:

   ```
   echo "[stage5] phase=<phase_num> layer=<layer_idx> step=generate-prompts" >> ${WORK_DIR}/fm_agent.log
   python3 ~/.claude/skills/fm-agent/tools/generate_batch_prompts.py --work-dir ${WORK_DIR} --phase <phase_num> --layers <layer_idx> >> ${WORK_DIR}/fm_agent.log 2>&1
   ```

2. Read the manifest at:

   ```
   ${WORK_DIR}/spec_prompts/batch_prompts_<project>_phase<NN>/manifest.json
   ```

   `<project>` is the `project` field from `${WORK_DIR}/phases.json`. `<NN>` is the zero-padded phase number. Extract the `batches` list. If `manifest.json` does not exist (no functions in this layer), log a warning and `continue` to the next layer.

3. Compute pending batches:

   ```
   python3 ~/.claude/skills/fm-agent/tools/pending_batches.py <proj_dir> ${WORK_DIR}/spec_prompts/batch_prompts_<project>_phase<NN>/manifest.json
   ```

   The script writes one 0-based batch index per line. If the output is empty, this layer is fully done — `continue` to the next layer.

4. Retry loop, up to **5 attempts**:

   Within an attempt:

   a. Re-run `pending_batches.py` to get the current pending list.

   b. If the list is empty, break out of the retry loop (success for this layer).

   c. Dispatch up to `WORKERS` (default 10) subagents in parallel via the Agent tool with `run_in_background=true` and `subagent_type=general-purpose`. Each subagent processes exactly one pending batch index. If there are more pending batches than `WORKERS`, dispatch the first `WORKERS` of them now and pick up the rest in a subsequent attempt (after the next `pending_batches.py` re-check). Use the prompt template in the next subsection.

   d. Wait for all dispatched subagents to complete via the Agent tool's notification mechanism — do NOT poll in a sleep loop.

   e. Re-run `pending_batches.py`. Compare the new pending list to the pre-attempt list:

      - If the pending count strictly decreased (progress), re-loop without delay. More attempts remain even if not all batches are ready.
      - If the pending count is unchanged (NO progress) and `attempt < 5`, sleep 10 seconds, then loop.
      - If `attempt == 5` and the pending list is still non-empty, log a warning to `${WORK_DIR}/fm_agent.log` (e.g. `[stage5] phase=<N> layer=<L> WARN: 5 attempts exhausted, <K> batches still pending: [<indices>]`) and proceed to the next layer. Do NOT exit the skill — partial output is still valuable.

5. Logging: every Bash invocation in this stage appends stdout+stderr to `${WORK_DIR}/fm_agent.log`. Prepend a header line per major step using `echo "[stage5] phase=<N> layer=<L> attempt=<A> step=<step>" >> ${WORK_DIR}/fm_agent.log` so the log is greppable.

### Subagent prompt template (per-batch dispatch)

When dispatching, construct exactly this prompt and pass it to the Agent tool. Substitute the placeholders before sending; everything else is verbatim.

```
You are a per-batch spec-generation subagent for the fm-agent skill.

Inputs:
- PROJECT_DIR: <absolute path of proj_dir>
- WORK_DIR: <absolute path of proj_dir>/fm_agent
- BATCH_PROMPT: <absolute path of the batch prompt .txt file for this batch>
- BATCH_INDEX: <integer batch index from manifest.json>

Read these files in order:
1. ~/.claude/skills/fm-agent/resources/system_prompt.md (mandatory format rules)
2. ~/.claude/skills/fm-agent/resources/batch_spec.md (the per-batch instructions)
3. <BATCH_PROMPT> (lists the functions to spec for this batch + caller expectations)
4. <WORK_DIR>/spec_prompts/domain_context/engine_overview.txt
5. <WORK_DIR>/spec_prompts/domain_context/phase_<NN>_types.txt
6. If <PROJECT_DIR>/SPEC.md exists, read it and treat as authoritative ground truth.

Then, for each function file listed in the batch prompt:
- Read its current content.
- If it already starts with [SPEC] markers, skip (already done).
- Otherwise, generate [SPEC] and [INFO] blocks per the rules in batch_spec.md and system_prompt.md.
- Use the Write tool to overwrite the file with: [SPEC] block, then [INFO] block, then the UNCHANGED original source.

Final report (last line of your response, exact format):
- BATCH OK <batch_index> <count>/<total>
- BATCH PARTIAL <batch_index> written=<count> skipped=<comma-separated-function-names>

Allowed tools: Read, Write, Bash. Do NOT modify any file outside <WORK_DIR>/.
```

The `<NN>` in line 5 is the zero-padded phase number for this batch.

After the subagent returns, parse the last line. Either of `BATCH OK ...` or `BATCH PARTIAL ...` indicates the subagent completed normally; the actual readiness check is `pending_batches.py`, which is the source of truth.

### Parallelism / dispatch fallbacks

Stage 5 has three execution tiers, in preference order. Pick the highest tier the runtime supports:

**Tier 1 — Parallel Agent dispatch.** Use the `Agent` tool with `run_in_background=true`, dispatching up to `WORKERS` per-batch subagents at a time and waiting for completion notifications. This mirrors FM-Agent's `MAX_WORKERS` parallel `subprocess.Popen` model.

**Tier 2 — Sequential Agent dispatch.** If `run_in_background=true` is rejected by the harness on the first call, fall back to one Agent call at a time, blocking on each subagent's return before launching the next. The retry loop, 5-attempt budget, and per-batch prompt template are unchanged. Log the fallback:

```
echo "[stage5] WARN: parallel Agent dispatch unsupported; falling back to sequential" >> ${WORK_DIR}/fm_agent.log
```

**Tier 3 — Inline parent execution.** If the `Agent` tool is unavailable entirely (no `Agent` tool in the runtime's tool list), the parent (you, executing the skill) performs the per-batch work directly:

1. For each pending batch index, read the batch prompt file at `${WORK_DIR}/spec_prompts/batch_prompts_<project>_phase<NN>/<batch_file>`.
2. Read `~/.claude/skills/fm-agent/resources/system_prompt.md` and `~/.claude/skills/fm-agent/resources/batch_spec.md` (the per-batch instructions). Read the domain context files. Read `${proj_dir}/SPEC.md` if present.
3. For each function file listed in the batch prompt, generate `[SPEC]/[INFO]` blocks and overwrite the file (preserving the original source body unchanged after the blocks). Use the Write tool, not Bash.
4. Move on to the next pending batch.

In Tier 3 mode the 5-attempt retry loop still applies — between attempts, re-run `pending_batches.py` to determine which batches still need work. Log the fallback:

```
echo "[stage5] WARN: Agent tool unavailable; executing per-batch work inline" >> ${WORK_DIR}/fm_agent.log
```

### Logging summary

Every Bash invocation in Stage 5 appends to `${WORK_DIR}/fm_agent.log` via `>> ${WORK_DIR}/fm_agent.log 2>&1`. Each major step is preceded by an `echo "[stage5] phase=<N> layer=<L> attempt=<A> step=<...>" >> ${WORK_DIR}/fm_agent.log` header so per-layer/per-attempt activity is easy to grep.

## Stage 6 — Logic verification

This stage runs **inline in the parent skill instance** — no subagents. Per-function logic verification is cheap reasoning, the function file is self-contained (the `[SPEC]` block is right above the source), and inline avoids subagent-spawning overhead × #functions.

### Workflow

1. Read these three resources **once** at the start of Stage 6 and keep them in active context throughout:

   - `~/.claude/skills/fm-agent/resources/verification_prompt.md` — the Hoare-style orchestration algorithm (Section 2) and output schema
   - `~/.claude/skills/fm-agent/resources/block_post_condition.md` — post-condition generation template (applied once per block in Step 2a)
   - `~/.claude/skills/fm-agent/resources/check_block_vs_spec.md` — spec-implication check template + per-language expertise (applied at terminating blocks in Step 2b)

2. Compute the list of files to verify. Walk `${WORK_DIR}/extracted_functions/` and keep every file for which `is_file_ready(path)` is `True` (has at least 2 `[SPEC]` and 2 `[INFO]` markers). A small Bash one-liner suffices:

   ```
   python3 -c '
   import os, sys
   sys.path.insert(0, os.path.expanduser("~/.claude/skills/fm-agent/tools"))
   from file_utils import is_file_ready
   root = "${WORK_DIR}/extracted_functions"
   for dp, _, fns in os.walk(root):
       for fn in fns:
           p = os.path.join(dp, fn)
           if is_file_ready(p):
               print(p)
   '
   ```

   `tools/scan_layer_status.py` can be used as a per-layer cross-check if you need to debug coverage.

3. For each function file (sequentially, no subagents):

   a. Compute the result path. If `<abs>` is the function file's absolute path and `<rel>` is its path relative to `${WORK_DIR}/extracted_functions/`, then:

      ```
      RESULT_PATH=${WORK_DIR}/logic_verification_results/<rel-no-ext>.json
      ```

      where `<rel-no-ext>` is `<rel>` with the file extension stripped (e.g. `extracted_functions/src/lib-rs/percent_decode_str.rs` → `logic_verification_results/src/lib-rs/percent_decode_str.json`). Create intermediate directories with `mkdir -p "$(dirname $RESULT_PATH)"`.

   b. **Resume short-circuit:** if `RESULT_PATH` already exists and parses as JSON with a `verdict` field, skip this file.

   c. Run the block decomposer. Capture stdout as the decomposition JSON:

      ```
      python3 ~/.claude/skills/fm-agent/tools/block_decompose.py --function <abs>
      ```

      If exit ≠ 0 or stdout is not valid JSON, write `{"function": "<abs>", "verdict": "ERROR", "gaps": null}` to `RESULT_PATH` and continue to the next file.

   d. Apply the **Hoare-style block-by-block verification algorithm** from `verification_prompt.md` Section 2, using the decomposition JSON from step (c). The algorithm: initialises `current_pre` from `spec_pre_condition`; iterates over `blocks`; for each block generates a post-condition (Step 2a, using `block_post_condition.md`) and, when the block terminates or is last, checks post ⊇ spec (Step 2b, using `check_block_vs_spec.md`); a `Yes` counterexample immediately produces `MISMATCH`; completing all blocks produces `MATCH`. See `verification_prompt.md` for the exact retry logic, tag parsing, and fallback behaviour.

      Produce a verdict `MATCH`, `MISMATCH`, `SKIPPED`, or `ERROR`. If `MISMATCH`, `gaps` is populated with `spec_claim`, `actual_behavior`, `code_evidence`, `trigger_condition` as described in `verification_prompt.md` Section 3.

   e. Write `RESULT_PATH` with this exact schema:

      ```json
      {
        "function": "<absolute path to extracted file>",
        "verdict": "MATCH|MISMATCH|SKIPPED|ERROR",
        "gaps": null | {
          "spec_claim": "...",
          "actual_behavior": "...",
          "code_evidence": "...",
          "trigger_condition": "..."
        }
      }
      ```

   f. Append a one-line summary to `${WORK_DIR}/fm_agent.log`:

      ```
      echo "[stage6] $(date '+%Y-%m-%d %H:%M:%S') verified <rel>: <verdict>" >> ${WORK_DIR}/fm_agent.log
      ```

### Dispatch note

Stage 6 drives per-function verification inline. For large function sets (≥50), prefer Tier 3 per-batch subagents as described in `verification_prompt.md` Section 4, dispatching up to `WORKERS` at a time.

### Resume behavior

Files with an existing `${WORK_DIR}/logic_verification_results/<rel-no-ext>.json` are skipped. The skill ONLY (re-)verifies files that have a `[SPEC]` block (i.e. `is_file_ready` is true) but no result JSON yet. To force re-verification of a single file, delete its result JSON before resuming.

### Acceptance gate

After this stage, every function file in `${WORK_DIR}/extracted_functions/` for which `is_file_ready` is true should have a corresponding result JSON. Informational check (do not abort on mismatch — partial output is still valuable):

```
find ${WORK_DIR}/logic_verification_results -name '*.json' | wc -l
```

## Stage 7 — Bug validation

For each result with `verdict == MISMATCH`, dispatch a per-MISMATCH subagent (parallel up to `WORKERS`) that builds and runs a probe to confirm or refute the bug.

### Workflow

1. Enumerate MISMATCH results into a queue:

   ```
   for f in $(find ${WORK_DIR}/logic_verification_results -name '*.json'); do
       jq -r 'select(.verdict == "MISMATCH") | input_filename' "$f" 2>/dev/null
   done
   ```

   Equivalent: read each result JSON's `verdict` field via Python and emit the path when it equals `MISMATCH`. The output is a list of MISMATCH result file paths.

2. **Resume behavior.** For each MISMATCH result path, derive its `BUG_ID` (relative path under `${WORK_DIR}/logic_verification_results/`, drop the `.json` extension, replace `/` with `--`). If `${WORK_DIR}/bug_validation/<BUG_ID>.result.json` already exists, skip — already validated in a prior run.

3. **Dispatch up to `WORKERS` per-MISMATCH subagents in parallel** via the Agent tool with `run_in_background=true` and `subagent_type=general-purpose`. The protocol mirrors Stage 5: dispatch up to `WORKERS` at a time, wait for completion via Agent notifications (do NOT poll in a sleep loop), refill from the queue. Each subagent processes exactly one MISMATCH.

   **Same dispatch fallbacks as Stage 5 apply**: Tier 1 parallel-Agent → Tier 2 sequential-Agent → Tier 3 inline parent execution if the `Agent` tool is unavailable entirely. In Tier 3, the parent reads `~/.claude/skills/fm-agent/resources/bug_validator.md` directly and runs the probe build/execute Bash commands itself, classifying the result inline. Log the fallback the same way as Stage 5.

4. **Subagent prompt template.** Construct exactly this prompt and pass it to the Agent tool. Substitute the placeholders before sending; everything else is verbatim.

   ```
   You are a per-MISMATCH bug-validation subagent for the fm-agent skill.

   Inputs:
   - PROJECT_DIR: <absolute path of proj_dir>
   - WORK_DIR: <absolute path of proj_dir>/fm_agent
   - RESULT_FILE: <absolute path under WORK_DIR>/logic_verification_results/<rel>.json
   - BUG_ID: <derived; replace "/" with "--" in the rel path under logic_verification_results, drop the .json extension>

   Read these files in order:
   1. ~/.claude/skills/fm-agent/resources/bug_validator.md (full instructions including the Rust probe recipe)
   2. <RESULT_FILE> (extract spec_claim, actual_behavior, code_evidence, trigger_condition from gaps)
   3. The source file referenced by the result (the JSON's "function" field)

   Then follow bug_validator.md to:
   - Design a minimal probe that exercises the suspected discrepancy via the public API.
   - For Rust projects: build and run an isolated cargo project under <WORK_DIR>/bug_validation/probe_<BUG_ID>/ (per the recipe in bug_validator.md — do NOT pollute the project's own target/ or Cargo.lock).
   - For non-Rust projects in v1: record confirmation_status: error with reason "v1 probe recipe not available for <language>".
   - Classify the result: confirmed / not_confirmed / error.
   - Write to <WORK_DIR>/bug_validation/:
     - <BUG_ID>.md (Markdown report)
     - <BUG_ID>.result.json (machine-readable result)
     - _probe_<BUG_ID>.<ext> (the standalone probe source, for reproducibility)
     - probe_<BUG_ID>/ directory (the cargo project, for Rust)

   Final report (last line of your response, exact format):
   - VALIDATION <BUG_ID> confirmed
   - VALIDATION <BUG_ID> not_confirmed
   - VALIDATION <BUG_ID> error

   Allowed tools: Read, Write, Bash. Constrain all writes to <WORK_DIR>/bug_validation/.
   Maximum 3 build/run attempts before declaring error.
   ```

5. Wait for all dispatched subagents to complete via the Agent tool's notification mechanism.

6. After all subagents return, roll up the per-bug results into a single summary:

   ```
   python3 ~/.claude/skills/fm-agent/tools/write_validation_summary.py ${WORK_DIR}
   ```

   The script reads every `${WORK_DIR}/bug_validation/*.result.json`, sorts by `confirmation_status` (confirmed → not_confirmed → error), and writes `${WORK_DIR}/bug_validation/summary.json` with `total_reported`, `total_confirmed`, `total_not_confirmed`, `total_error`, and the full `bugs` array.

### Caveats

- **Risk #1 — language coverage.** Only Rust has a v1 probe recipe. For non-Rust projects, subagents must record `confirmation_status: error` with `error_reason: "v1 probe recipe not available for <language>"`. The MISMATCH report Markdown still gets written; only the runtime confirmation step is skipped.
- **Risk #3 — silent subagent failure.** If a subagent silently fails (no `VALIDATION ...` final line, no `<BUG_ID>.result.json` produced), the parent treats it as an error and moves on to the next MISMATCH. `write_validation_summary.py` will reflect missing results: bugs without a `.result.json` simply do not appear in the summary, so the parent should detect this by comparing the MISMATCH queue size against `total_reported` and log a warning to `${WORK_DIR}/fm_agent.log` if they differ.
- Each per-MISMATCH subagent is independent — failures in one do not block the others. Path-confinement still applies: subagent writes are restricted to `${WORK_DIR}/bug_validation/`.

## Final summary

Read `${WORK_DIR}/bug_validation/summary.json`. Print a one-line confirmed-bug count and a one-line breakdown:

```
[fm-agent] Confirmed bugs: <total_confirmed>
[fm-agent] Reported: <total_reported>, Confirmed: <total_confirmed>, Not confirmed: <total_not_confirmed>, Errors: <total_error>
```

Then print the workspace path and the summary path so the user can inspect:

```
[fm-agent] Workspace: ${WORK_DIR}
[fm-agent] Summary:   ${WORK_DIR}/bug_validation/summary.json
```

If `total_confirmed > 0`, list the confirmed bug IDs and the absolute paths to their Markdown reports so the user can navigate to them quickly:

```
[fm-agent] Confirmed bug reports:
  - <bug_id>: ${WORK_DIR}/bug_validation/<bug_id>.md
  - ...
```

Iterate over the `bugs` array in `summary.json`, filter by `confirmation_status == "confirmed"`, and emit one line per entry using the bug's `id` and `detail_file` fields.
