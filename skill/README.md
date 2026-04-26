# fm-agent — formal-methods spec generation as a Claude skill

A Claude Code skill that generates behavioral specifications for every function in a project, runs a logic verifier to find spec/code mismatches, and confirms suspected bugs by compiling and running an isolated probe. Adapted from the original Python [FM-Agent](https://github.com/haoran-ding/FM-Agent) so it runs entirely inside a Claude session — no OpenRouter, no opencode, no API keys beyond your Claude subscription.

## Usage

```
/fm-agent /path/to/project
```

Optional flags: `--workers N` (default `3`), `--phases 1,2,3` (default: all phases).

The skill writes its workspace at `<proj_dir>/fm_agent/`, leaves project source untouched, and resumes a prior run if `<proj_dir>/fm_agent/phases.json` already exists. To start fresh, `rm -rf <proj_dir>/fm_agent/`.

## What it produces

Under `<proj_dir>/fm_agent/`:

- `phases.json` — call-graph phases of the project
- `extracted_functions/` — per-function source files, each with a `[SPEC]` post-condition block prepended as comments
- `logic_verification_results/<rel>.json` — per-function `MATCH`/`MISMATCH` verdict
- `bug_validation/<id>.md` — Markdown report for each MISMATCH including the probe output
- `bug_validation/summary.json` — aggregate counts (`total_reported`, `total_confirmed`, etc.)

## When to seed `<proj_dir>/SPEC.md`

If the project has an authoritative specification (e.g. an excerpt of a WHATWG / RFC standard), drop it as `SPEC.md` next to the project root. The skill reads it during setup and instructs each per-batch subagent to ground the generated `[SPEC]` blocks in its anchors. This dramatically improves the precision of citations (and, downstream, the false-positive rate of the verifier).

The companion script `scripts/whatwg_spec_to_md.py` in the rust-url repo is one example of how to produce a SPEC.md from an HTML standard.

## Probe execution (v1)

Bug validation currently has a probe recipe only for **Rust** projects: the per-bug subagent creates an isolated cargo project under `<proj_dir>/fm_agent/bug_validation/probe_<id>/` with a path-dep on the project under test. For non-Rust projects, MISMATCHes are reported but probes are skipped (`confirmation_status: error`).

## Internals

- `SKILL.md` — orchestrator, read by Claude when the skill is invoked
- `resources/` — prompts (system rules, setup workflow, batch-spec workflow, bug-validator workflow, language-aware verification prompt)
- `tools/` — deterministic Python helpers (function extraction, call-graph layering, batch prompt generation, summary roll-up); invoked via Bash

The deterministic helpers were copied verbatim from FM-Agent's `src/`, with CLI shims added where needed. The LLM-orchestration layer (subprocess calls into opencode + OpenRouter clients) was replaced by skill instructions that direct Claude itself to perform the prompts using its native tools (`Read`, `Write`, `Bash`, `Agent`). Per-batch and per-MISMATCH parallelism is preserved via `Agent` with `run_in_background=true` (default 3 concurrent workers, configurable via `--workers`).
