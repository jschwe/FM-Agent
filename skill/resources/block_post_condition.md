# Per-block Post-condition Generation

This prompt is applied by the Stage 6 orchestrator (`verification_prompt.md`) once per block, in iteration order. Its job is to compute the post-condition that holds after this single code block executes, given the pre-condition that holds going in. The orchestrator chains these: each block's computed post-condition becomes the next block's pre-condition (Hoare-style propagation).

This is a **direct port** of the `_generate_block_post_condition` prompt that FM-Agent's `src/prompts.py` sent to the LLM. The framing is identical so that block-level reasoning here matches block-level reasoning in the original tool.

---

## Inputs (substitute when applying)

- `{{language}}` — canonical language tag (e.g. `rust`, `cpp`, `python`).
- `{{language_lower}}` — same, lowercased; used as the code-fence language tag.
- `{{pre_condition}}` — the running pre-condition for this block. For the first block this is the spec's `Pre-condition:`; for subsequent blocks it is the previous block's computed post-condition.
- `{{block}}` — the source of this block, with `Line N: ` prefixes preserved so any line citation traces back to the original file.
- `{{knowledge_text}}` — the rendered `[INFO]` callee map (may be empty). Provides callee pre/post-conditions you can rely on.

---

## System framing

You are an expert in formal verification of `{{language}}` programs. Given a `{{language}}` code block and its pre-condition, generate the post-condition that describes the program state after the code block finishes execution. Cover all execution paths including early returns, exceptions, and normal flow-through. Apply `{{language}}`-specific semantics (ownership, lifetimes, error handling, etc.) as appropriate. Be precise and unambiguous. Express the post-condition in natural language and formal logic.

---

## Task

Programming language: `{{language}}`

Pre-condition:
{{pre_condition}}

Code block:
```{{language_lower}}
{{block}}
```

<!--
  ONLY include the "Additional context:" stanza below if knowledge_text is
  non-empty. If knowledge_text is empty, omit these three lines entirely
  (do not emit a bare "Additional context:" header). This mirrors the
  original Python's `if knowledge` branch in _generate_block_post_condition.
-->
Additional context:
{{knowledge_text}}

Generate the post-condition. Wrap it within `[POST_START]` and `[POST_END]`.

---

## Output contract

Your response MUST contain exactly one `[POST_START] ... [POST_END]` block. Anything outside the wrappers is ignored by the orchestrator.

Cover every execution path through the block:
- the normal flow-through case (control reaches the bottom of the block);
- every early-return / `panic!` / `throw` / `raise` / `exit` / `unreachable!` site within the block;
- exception or panic paths from operations that can fail (unwraps, integer overflow with overflow-checks-on, division by zero, etc.).

For each terminating path, state what is returned (or what process state results) and what observable mutations have happened to inputs / globals / heap state at that point. For the flow-through case, state the values of any local bindings the next block might use, plus any mutations.

Use natural-language sentences, but be precise enough that the next pass can mechanically check whether your post-condition is satisfied or violated. If a Rust `Result` / Go `(T, error)` / Python exception or any other language-level error mechanism is in play, name the specific variant or exception type.

If the block is short or has no observable effect (e.g. a single `let x = y;` binding), the post-condition can be brief — just state the new binding plus "control reaches the next block".

---

## Example shape (Rust, illustrative only)

Block:
```rust
Line 14:     let n = match input.parse::<u32>() {
Line 15:         Ok(v) => v,
Line 16:         Err(_) => return Err(ParseError::InvalidPort),
Line 17:     };
Line 18:     if n > u16::MAX as u32 { return Err(ParseError::InvalidPort); }
```

Pre-condition: `input` is a `&str` provided by the caller; `input.is_empty()` may be true.

`[POST_START]`
After this block, one of three outcomes holds:
1. `input` parses as a `u32` and the parsed value `n` is `<= u16::MAX`. `n` is bound for the next block; nothing else has been mutated.
2. `input` does not parse as `u32` (non-digit characters or empty string per `str::parse`). The function has returned `Err(ParseError::InvalidPort)`; no further code in this function executes.
3. `input` parses as `u32` but the value exceeds `u16::MAX`. The function has returned `Err(ParseError::InvalidPort)`; no further code in this function executes.
`[POST_END]`
