# Inline Logic Verification — Hoare-style Orchestrator

Read this file **once** at the start of Stage 6. Also read and keep in your active context:

- `~/.claude/skills/fm-agent/resources/block_post_condition.md` — post-condition generation template (one call per block)
- `~/.claude/skills/fm-agent/resources/check_block_vs_spec.md` — spec-implication check template + per-language expertise table (one call per terminating block)

---

## Section 1 — What this stage does

This stage faithfully ports FM-Agent's `src/reasoner.py:reasoner()` block-by-block Hoare-style verification. The original used synchronous OpenRouter LLM API calls for two operations per block; here **you are the LLM**. When a step says "apply the X.md protocol", it means: reason as instructed by that file's framing and task description, producing the tagged output it specifies.

The algorithm propagates a **running pre-condition** forward through the function's code blocks. At each block that contains a terminating statement (`return`, `panic!`, `throw`, `exit`, etc.) OR is the last block of the function, it checks whether the block's computed post-condition implies the spec's post-condition. A single counterexample anywhere produces `MISMATCH`; completing all blocks without one produces `MATCH`.

---

## Section 2 — Per-function procedure

### Step 0: Decompose the function

Run:

```bash
python3 ~/.claude/skills/fm-agent/tools/block_decompose.py --function <abs_path>
```

Capture stdout as the decomposition JSON. If the exit code is non-zero or stdout is not valid JSON, write `{"function": "<abs_path>", "verdict": "ERROR", "gaps": null}` to the result path and continue to the next function.

From the JSON, extract:

| Field | Use |
|---|---|
| `language` | language tag passed to both prompt templates |
| `spec_present` | if `false` → SKIPPED immediately |
| `spec_pre_condition` | the spec's Pre-condition; starting value of `current_pre` |
| `spec_post_condition` | the spec's Post-condition (Condition B for every check) |
| `knowledge_text` | rendered `[INFO]` callee map; may be empty string |
| `blocks` | array of `{index, source, has_terminating_stmt, is_last_block}` |
| `max_spc_iter` | retry budget (always 5; mirrors `MAX_SPC_ITER` in config.py) |

**If `spec_present == false`**: write `{"function": "<abs_path>", "verdict": "SKIPPED", "gaps": null}` and skip to the next function.

---

### Step 1: Initialize

```
current_pre  ←  spec_pre_condition
```

---

### Step 2: Block loop

For each block in the `blocks` array (in ascending `index` order):

#### 2a — Generate post-condition  (mirrors `_generate_block_post_condition`)

Apply the `block_post_condition.md` protocol:

- **System framing**: substitute `{{language}}` into the "System framing" section of `block_post_condition.md`.
- **Task**: substitute into the "Task" section of `block_post_condition.md`:
  - `{{language}}` / `{{language_lower}}` = `language` (lower-cased for the code fence)
  - `{{pre_condition}}` = `current_pre`
  - `{{block}}` = `block.source` (line-numbered source with `Line N:` prefixes)
  - `{{knowledge_text}}` = `knowledge_text`; **omit the "Additional context:" stanza entirely if `knowledge_text` is empty**
- Your response MUST contain exactly one `[POST_START] ... [POST_END]` block (per the output contract in `block_post_condition.md`).
- **Malformed-output retry**: if `[POST_START]...[POST_END]` is absent from your response, re-apply the task (same inputs) up to `max_spc_iter` additional times. On final failure, write `{"function": ..., "verdict": "ERROR", "gaps": null}` and skip to the next function.

Extract:
```
current_post  ←  content inside [POST_START] ... [POST_END]
```

---

#### 2b — Check post ⊇ spec  (mirrors `_check_post_implies_spec`)

**Only execute this step if**: `block.has_terminating_stmt == true` OR `block.is_last_block == true`.

Apply the `check_block_vs_spec.md` protocol:

- **System framing** (two-part, per the original `_check_post_implies_spec` system message):
  1. Select the language-specific entry from the "Language framing" section of `check_block_vs_spec.md` matching `language`. If not listed, use the fallback: *"You are an expert in logic, formal verification, and `<language>` programming."*
  2. Append the "Reasoning task" section of `check_block_vs_spec.md` verbatim.
- **User task**: substitute into the "User task" section of `check_block_vs_spec.md`:
  - `{{language}}` / `{{language_lower}}` = `language`
  - `{{block}}` = `block.source`
  - `{{post_condition}}` = `current_post`  (Condition A — what the code actually does)
  - `{{spec_post_condition}}` = `spec_post_condition`  (Condition B — what the spec requires)
  - `{{knowledge_text}}` = `knowledge_text`; **omit "Additional context:" stanza if empty**
- Your response MUST contain `[CHECK_START] ... [CHECK_END]`.
- **Malformed-output retry**: if `[CHECK_START]...[CHECK_END]` is absent, re-apply the task appending: *"Please format your answer with [CHECK_START] and [CHECK_END] tags."* up to `max_spc_iter` times. On final failure, treat the verdict as **No** and continue — conservative fallback matching the original `reasoner.py` line 180 behaviour.

**Parse verdict**: the first word (case-insensitive) inside `[CHECK_START]...[CHECK_END]` is either `Yes` (violation found) or `No` (no violation).

---

**If verdict is `Yes`**:

Extract from the response:
- `stmts` ← content of `[STMT_START]...[STMT_END]`; use `"(unable to extract)"` if absent.
- `reason` ← content of `[REASON_START]...[REASON_END]`; fall back to the full `[CHECK_START]...[CHECK_END]` content if absent.

**Immediately emit MISMATCH for this function.** Do NOT continue to the next block. Write:

```json
{
  "function": "<abs_path>",
  "verdict": "MISMATCH",
  "gaps": {
    "spec_claim":        "<the clause(s) of spec_post_condition that are violated>",
    "actual_behavior":   "<current_post>",
    "code_evidence":     "<stmts>",
    "trigger_condition": "<reason>"
  }
}
```

**If verdict is `No`**: continue to Step 2c.

---

#### 2c — Advance pre-condition

```
current_pre  ←  current_post
```

Proceed to the next block.

---

### Step 3: Final verdict

If the block loop completes without emitting MISMATCH:

```json
{
  "function": "<abs_path>",
  "verdict": "MATCH",
  "gaps": null
}
```

---

## Section 3 — Output schema

```json
{
  "function": "<absolute path to extracted function file>",
  "verdict": "MATCH" | "MISMATCH" | "SKIPPED" | "ERROR",
  "gaps": null | {
    "spec_claim":        "<text — which spec clause is violated>",
    "actual_behavior":   "<text — what the code actually does (the block post-condition)>",
    "code_evidence":     "<text — offending statements with Line N: prefixes>",
    "trigger_condition": "<text — concrete counterexample input and why it fails>"
  }
}
```

Verdict semantics:
- `SKIPPED`: `spec_present == false` (no `[SPEC]` block or Pre/Post markers absent).
- `ERROR`: `block_decompose.py` failed, output was not valid JSON, or post-condition generation failed after all retries.
- `MATCH`: every terminating block's post-condition implies the spec post-condition.
- `MISMATCH`: at least one terminating block's post-condition is contradicted by the spec post-condition for a concrete input.

---

## Section 4 — Dispatching (parent-side)

The Hoare loop above is per-function. The parent skill instance can drive it three ways, in preference order:

**Tier 1 — Inline parent execution.** Suitable for ≤30 functions. The parent runs `block_decompose.py`, applies the two prompts for each block, and writes the result file. Lowest latency, but linear in parent context.

**Tier 2 — Per-function subagents.** Recommended for finest-grained reasoning on medium-sized codebases. Dispatch one `general-purpose` subagent per function with `run_in_background=true`, up to `WORKERS` at a time. Use this prompt template:

```
You are a per-function Stage 6 verifier for the fm-agent skill.

Function file: <abs_path>
Result file:  <WORK_DIR>/logic_verification_results/<rel-no-ext>.json

Run the workflow in ~/.claude/skills/fm-agent/resources/verification_prompt.md
on this single function. Read the block_decompose.py output, then iterate blocks
applying block_post_condition.md (Step 2a) and, on terminating blocks,
check_block_vs_spec.md (Step 2b). Carry the post-condition forward as the next
block's pre-condition. Write the result JSON per Step 3.

Allowed tools: Read, Write, Bash. Constrain all writes to <WORK_DIR>/.

Final report (last line, exact format):
- VERIFY OK <rel> MATCH | MISMATCH | SKIPPED | ERROR
```

**Tier 3 — Per-batch subagents (fastest at high N).** Recommended for ≥50 functions. Bucket function files into batches of ~10–14, dispatch up to `WORKERS` subagents in parallel, each running the loop for its batch and writing one result JSON per function. The trade-off: less reasoning depth per file because the subagent juggles multiple functions in its context. Prefer Tier 2 when bug-detection completeness matters more than wall-clock time.

When dispatching any subagent tier, include in the prompt:
- the path to this file (`verification_prompt.md`) as the canonical workflow,
- the `block_decompose.py` invocation with the function's absolute path,
- explicit references to `block_post_condition.md` and `check_block_vs_spec.md` so the subagent does not improvise alternative prompts.
