# Setup & Codebase Understanding

You are Claude running the fm-agent skill. Read the codebase and write the three output files listed below directly in this session — do not delegate, do not stop after research.

If `${proj_dir}/SPEC.md` exists, read it and treat its text as authoritative for any ground-truth references in `engine_overview.txt`. Mention the file by absolute path so per-batch subagents downstream can find it.

**Required output files:**
1. `fm_agent/phases.json`
2. `fm_agent/spec_prompts/domain_context/engine_overview.txt`
3. `fm_agent/spec_prompts/domain_context/phase_NN_types.txt` (one per phase)

**Rules:**
- `fm_agent/` is a scratch workspace for your output files only. Treat it as separate from the project source code; ignore it when analyzing the codebase, and list **only project source paths** in `phases.json` (never any path under `fm_agent/`).
- Do not modify any existing files in the repository.
- Do not create or edit `AGENTS.md`, `README.md`, or any file outside `fm_agent/`.
- Do not run the project or install dependencies.
- Keep exploration minimal — read only what is needed to understand the module structure.
- Begin writing output files as soon as you have enough context. Do not over-analyze.

---

## Step 1 — Understand the Codebase & Write `phases.json`

Quickly scan the codebase structure and **immediately** write `fm_agent/phases.json` — a machine-readable description of every phase.

**Schema:**

```json
{
  "project": "<project_name>",
  "languages": ["<lang1, e.g. cpp>", "<lang2, e.g. python>"],
  "file_extensions": ["<ext1, e.g. cpp>", "<ext2, e.g. py>"],
  "phases": [
    {
      "phase": 1,
      "name": "<Human-readable phase name>",
      "description": "<One sentence: what this phase does in the data pipeline>",
      "modules": [
        {
          "name": "<module_name>",
          "source_files": ["<path/to/source>", "..."]
        }
      ],
      "depends_on_phases": []
    },
    {
      "phase": 2,
      "name": "<Phase name>",
      "description": "<One sentence>",
      "modules": [
        {
          "name": "<module_name>",
          "source_files": ["<path/to/source>"]
        }
      ],
      "depends_on_phases": [1]
    }
  ]
}
```

**Field rules:**

- `project` — name of the repo root
- `languages` — list of canonical lowercase language identifiers used in the project (e.g. `["cpp", "python"]`). For single-language projects, use a one-element list.
- `file_extensions` — list of file extensions without leading dot, one per language (e.g. `["cpp", "py"]`). Order should match `languages`.
- `phases[*].phase` — 1-indexed integer, unique, ascending
- `phases[*].name` — brief label
- `phases[*].description` — one sentence explaining what this phase does in the data pipeline
- `phases[*].modules[*].name` — matches the subdirectory name of the module
- `phases[*].modules[*].source_files` — paths **relative to `proj_dir`** (the directory passed to `main.py`), NOT relative to any enclosing monorepo root. For a `proj_dir` of `.../form_urlencoded/`, a file at `.../form_urlencoded/src/lib.rs` must be listed as `src/lib.rs` — never `form_urlencoded/src/lib.rs`. Verify each path is resolvable with `ls "$proj_dir/<path>"` before writing. Include **only files under `proj_dir`**; sibling crates or parent-directory files MUST NOT appear, even if the code under analysis depends on them. **Exclude all test files** (e.g., files in `test/`, `tests/`, `__tests__/` directories, or files named `*_test.*`, `test_*.*`, `*_spec.*`).
- `phases[*].depends_on_phases` — list of phase numbers whose outputs this phase consumes (empty list for phases with no dependencies)

Each source file must belong to **at most one phase**. If the same file appears in more than one phase's `modules[*].source_files`, the `phases.json` is invalid and must be corrected before proceeding.

Each phase must be **self-contained**: all source files for a module in that phase must be listed explicitly. No phase may silently depend on files listed in another phase's modules.

**Implementation tip:** Use a glob or `find` command to list source files per directory. Do not enumerate files by hand. Filter out test files (`test/`, `tests/`, `__tests__/`, `*_test.*`, `test_*.*`, `*_spec.*`). Write `fm_agent/phases.json` immediately after listing files — do not delay.

**After writing `fm_agent/phases.json`, proceed to Step 2 immediately. Do not revisit or refactor Step 1.**

---

## Step 2 — Write Domain Context Files

### Write `fm_agent/spec_prompts/domain_context/engine_overview.txt`

Describe the overall system:
- Architecture: what the pipeline stages are and how data flows between them
- Encoding conventions: how each data type is stored (scaled integers, date offsets, dictionary codes, string layouts)
- Key precomputed data structures and their invariants (e.g., join maps, range indices)
- Important invariants of every phase

If a `${proj_dir}/SPEC.md` (or a comparable canonical specification document) exists, include its absolute path here and mark it as the authoritative ground truth that downstream batch subagents must read before generating specs.

### Write `fm_agent/spec_prompts/domain_context/phase_NN_types.txt` for each phase

For each phase, describe:
- All structs and types that functions in this phase produce or consume
- Field types and valid value ranges
- Encoding rules (with explicit formulas, e.g., `date_field[i] = actual_days - base_date_days`)
- Invariants that must hold in this phase
- Entry point function signatures

These files are given to spec-writing subagents as context. Without them, subagents will write generic specs that miss the domain-specific invariants.

---

## Checklist

**Before finishing, verify all of the following exist (use `ls` to confirm):**

- [ ] `fm_agent/phases.json` exists and is valid JSON
- [ ] `fm_agent/spec_prompts/domain_context/engine_overview.txt` exists
- [ ] `fm_agent/spec_prompts/domain_context/phase_NN_types.txt` exists for each phase

**If any file is missing, create it now before ending.**
