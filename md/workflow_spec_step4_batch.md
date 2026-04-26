# Spec Generation — Process One Batch

You are given a single batch prompt file path in the prompt. Your ONLY job is to generate behavioral specs for the functions listed in that batch. Do NOT run any other scripts or orchestrate anything — just read, generate, and write.

---

## Instructions

1. Read the batch prompt `.txt` file specified in the prompt — it lists the functions to spec and provides caller expectations
2. Read `fm_agent/spec_prompts/system_prompt.md` for mandatory spec format rules
3. Read any domain context files mentioned in the batch prompt (e.g., `engine_overview.txt`, `phase_NN_types.txt`)
4. For EACH function listed in the batch prompt:
   a. Read the extracted function file
   b. If layer > 0, read earlier-layer caller specs mentioned in the batch prompt
   c. Generate a behavioral spec following the `[SPEC]` format
   d. Generate callee expectations in `[INFO]` format
   e. Write the COMPLETE file — prepend `[SPEC]` and `[INFO]` blocks, followed by the **UNCHANGED** original source code
   f. Save the file back to the **SAME path** (overwriting the original)

---

## Spec Format

Replace `<comment>` with the single-line comment prefix for the source language (`//` for C++/Java/Go/Rust/JavaScript/TypeScript, `#` for Python/Ruby/Shell, etc.):

```
<comment> [SPEC]
<comment> Unit: <file path relative to repo root>
<comment>
<comment> <FunctionName>(<params>) -> <ReturnType>
<comment>
<comment> Pre-condition:
<comment>   - ...
<comment>
<comment> Post-condition:
<comment>   - ...
<comment> [SPEC]

<comment> [INFO]
<comment> <callee_name>(<params>) -> <ReturnType>
<comment>   Pre-condition: ...
<comment>   Post-condition: ...
<comment> [SPLIT]
<comment> <another_callee>(<params>) -> <ReturnType>
<comment>   Pre-condition: ...
<comment>   Post-condition: ...
<comment> [INFO]

<original source code unchanged>
```

If the function has no callees: `<comment> (no callees)` between the `<comment> [INFO]` markers.

---

## Rules

| ✅ Do | ❌ Do Not |
|------|----------|
| Describe data invariants: lengths, types, encoding, valid ranges | Name internal helper functions called |
| Describe sort order and output format contracts | Describe loop structure or branch choices |
| Describe error contract: what throws and under what exact condition | Enumerate switch cases or dispatch entries by name |
| Use verifiable, falsifiable claims | Use vague terms: "correctly handles", "processes", "manages" |
| Describe the governing invariant across all code paths | Name specific set members "as examples" |

```
MUST NOT modify source code — only prepend [SPEC] and [INFO] blocks
MUST follow system_prompt.md rules: behavioral specs, not implementation descriptions
MUST process ALL functions in the batch — do not stop early
```

**You MUST complete ALL functions in the batch before exiting.**

---

## IMPORTANT: Tool Usage

- Use the **Read** tool to read files. Do NOT output raw JSON tool calls like `[tool_use: read, input: {...}]` — that is plain text and will NOT execute.
- Use the **Write** tool to save files. Do NOT output raw JSON tool calls like `[tool_use: write, input: {...}]`.
- If a file read or write does not produce a tool response, you used the wrong format. Stop and retry with the correct tool.

---

## Project-specific ground truth

Before generating specs for any function in this project:

1. If a `SPEC.md` (or any `*.spec.md`) file exists at the repository root or alongside the source file being spec'd, **read it first** and treat its normative text as ground truth for `[SPEC]` generation.
2. For the `percent_encoding` crate specifically, the authoritative specification is the **WHATWG URL Standard**, section [Percent-encoded bytes](https://url.spec.whatwg.org/#percent-encoded-bytes). Prefer the anchors `#percent-encode`, `#percent-decode`, `#string-percent-decode`, `#string-percent-encode-after-encoding`, `#utf-8-percent-encode`, and the named percent-encode sets (`#c0-control-percent-encode-set`, `#fragment-percent-encode-set`, `#query-percent-encode-set`, `#special-query-percent-encode-set`, `#path-percent-encode-set`, `#userinfo-percent-encode-set`, `#component-percent-encode-set`, `#application-x-www-form-urlencoded-percent-encode-set`).
3. In every `[SPEC]` block you emit for this project, **cite the spec anchor** that governs the function's post-condition (e.g. `// Per https://url.spec.whatwg.org/#percent-decode step 2.2: %-byte with non-hex-digit follower is passed through unchanged`).
4. When the implementation's behavior cannot be reconciled with the cited spec clause, record the discrepancy as a bug candidate in the `[SPEC]` pre/post-conditions — do not paper over it by matching the spec to the code. The bug-validator downstream will confirm.
5. RFC 3986 is **not** the governing spec for this crate. Do not cite it as ground truth unless the code under inspection explicitly references it.
