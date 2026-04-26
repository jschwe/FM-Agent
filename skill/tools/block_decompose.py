#!/usr/bin/env python3
"""
Deterministic block-decomposition helper for Stage 6 of the fm-agent skill.

Ports the deterministic parts of FM-Agent's src/reasoner.py:
  - parsing Pre-condition / Post-condition out of the [SPEC] block
  - splitting a function source into syntactic blocks (~GRANULARITY lines,
    respecting brace boundaries for braced languages)
  - language-specific detection of terminating statements (return / panic /
    throw / exit / etc.)

Does NOT make any LLM calls. All LLM reasoning is delegated to the
verification_prompt.md / block_post_condition.md / check_block_vs_spec.md
prompts that the agent runs against the JSON output of this script.

CLI:
  python3 block_decompose.py --function <abs-path> [--language <lang>]
                             [--granularity 40]
  Emits one JSON object on stdout with the schema documented at the bottom
  of this file.

Behavior preserved verbatim from FM-Agent commit on which the new skill is
based. If you change the splitting algorithm here, the new skill's Stage 6
will diverge from the original tool's reasoner.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

# Default block size in lines. Mirrors `GRANULARITY` in FM-Agent/config.py.
DEFAULT_GRANULARITY = 40

# Maximum retry iterations for malformed LLM responses in the orchestrator.
# Mirrors `MAX_SPC_ITER` in FM-Agent/config.py. Exported here so the
# orchestrator prompt can reference one source of truth.
MAX_SPC_ITER = 5

# Maps file extensions to canonical language identifiers used by both the
# splitter and the per-language terminating-statement regex table. Mirrors
# the EXT_TO_LANG map in tools/extract.py so the two stay in sync.
_EXT_TO_LANG = {
    "cpp": "cpp", "cc": "cpp", "cxx": "cpp", "c": "c",
    "h": "cpp", "hpp": "cpp",
    "py": "python",
    "go": "go",
    "rs": "rust",
    "java": "java",
    "ts": "typescript", "tsx": "typescript",
    "js": "javascript", "jsx": "javascript",
    "cu": "cuda", "cuh": "cuda",
    "ets": "arkts",
}

# Per-language regex matching any statement form that ends control flow.
# Verbatim port of `_TERMINATING_PATTERNS` in FM-Agent/src/reasoner.py.
_TERMINATING_PATTERNS = {
    "rust":       r'\b(return\b|panic!\s*\(|std::process::exit\s*\(|unreachable!\s*\()',
    "c":          r'\b(return\b|exit\s*\(|_Exit\s*\(|abort\s*\(|longjmp\s*\()',
    "c++":        r'\b(return\b|exit\s*\(|_Exit\s*\(|abort\s*\(|throw\s|std::terminate\s*\(|std::exit\s*\()',
    "cpp":        r'\b(return\b|exit\s*\(|_Exit\s*\(|abort\s*\(|throw\s|std::terminate\s*\(|std::exit\s*\()',
    "python":     r'\b(return\b|sys\.exit\s*\(|raise\s|exit\s*\(|quit\s*\()',
    "cuda":       r'\b(return\b|exit\s*\(|_Exit\s*\(|abort\s*\(|__trap\s*\()',
    "java":       r'\b(return\b|throw\s|System\.exit\s*\()',
    "go":         r'\b(return\b|panic\s*\(|log\.Fatal\w*\s*\(|os\.Exit\s*\()',
    "c#":         r'\b(return\b|throw\s|Environment\.Exit\s*\()',
    "kotlin":     r'\b(return\b|throw\s|exitProcess\s*\(|System\.exit\s*\()',
    "swift":      r'\b(return\b|throw\s|fatalError\s*\(|preconditionFailure\s*\(|exit\s*\()',
    "php":        r'\b(return\b|throw\s|die\s*\(|exit\s*\()',
    "ruby":       r'\b(return\b|raise\s|abort\s*\(|exit\s*\(|exit!\s*\()',
    "scala":      r'\b(return\b|throw\s|sys\.exit\s*\(|System\.exit\s*\()',
    "dart":       r'\b(return\b|throw\s|exit\s*\()',
    "javascript": r'\b(return\b|throw\s|process\.exit\s*\()',
    "typescript": r'\b(return\b|throw\s|process\.exit\s*\()',
    "arkts":      r'\b(return\b|throw\s|process\.exit\s*\()',
}

_GENERIC_TERMINATING_PATTERN = r'\b(return\b|exit\s*\(|raise\s|throw\s|abort\s*\()'


def parse_spec_conditions(spec_text: str) -> tuple[str | None, str | None]:
    """Extract Pre-condition and Post-condition strings from a [SPEC] body.

    Verbatim port of `_parse_spec_conditions` in FM-Agent/src/reasoner.py.
    Returns (pre, post); either may be None if the marker is missing.
    """
    pre_match = re.search(r'Pre-condition:\s*\n(.*?)(?=\nPost-condition:|\Z)', spec_text, re.DOTALL)
    post_match = re.search(r'Post-condition:\s*\n(.*)', spec_text, re.DOTALL)
    pre = pre_match.group(1).strip() if pre_match else None
    post = post_match.group(1).strip() if post_match else None
    return pre, post


def compute_brace_depth_per_line(lines: list[str]) -> list[int]:
    """Brace depth after processing each line, ignoring strings and comments.

    Verbatim port of `_compute_brace_depth_per_line` in reasoner.py. The
    string/char/comment skip-states preserve the original heuristic exactly,
    including the simplification that a `/* ... */` block opening on one line
    has its braces ignored by the rest of that line only (cross-line block
    comments still count braces conservatively — same as the original).
    """
    depths: list[int] = []
    depth = 0
    for line in lines:
        i = 0
        while i < len(line):
            ch = line[i]
            # Skip string literals
            if ch == '"':
                i += 1
                while i < len(line):
                    if line[i] == '\\':
                        i += 2
                        continue
                    if line[i] == '"':
                        i += 1
                        break
                    i += 1
                continue
            # Skip char literals
            if ch == "'":
                i += 1
                while i < len(line):
                    if line[i] == '\\':
                        i += 2
                        continue
                    if line[i] == "'":
                        i += 1
                        break
                    i += 1
                continue
            # Line comment — skip rest of line
            if ch == '/' and i + 1 < len(line) and line[i + 1] == '/':
                break
            # Block comment
            if ch == '/' and i + 1 < len(line) and line[i + 1] == '*':
                i += 2
                while i < len(line):
                    if line[i] == '*' and i + 1 < len(line) and line[i + 1] == '/':
                        i += 2
                        break
                    i += 1
                continue
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
            i += 1
        depths.append(depth)
    return depths


def _split_simple(func: str, granularity: int) -> list[str]:
    """Length-based split for languages without braces (Python).

    Verbatim port of `_split_into_blocks` in reasoner.py.
    """
    lines = func.strip().split('\n')
    total = len(lines)
    if total <= granularity:
        return [func.strip()]
    blocks: list[str] = []
    i = 0
    while i < total:
        remaining = total - i
        if remaining <= granularity * 2:
            blocks.append('\n'.join(lines[i:]))
            break
        end = i + granularity
        blocks.append('\n'.join(lines[i:end]))
        i = end
    return blocks


def split_into_blocks(func: str, language: str, granularity: int = DEFAULT_GRANULARITY) -> list[str]:
    """Split a function body into syntactic blocks of ~granularity lines.

    Verbatim port of `_split_into_blocks_braced` in reasoner.py:
      * Python falls back to the simple length-based split.
      * Other languages compute brace depth and only split at points where
        the depth returns to the function's "entry depth", to avoid cutting
        through a half-open block.
      * If brace depth never moves (e.g. macro-only code), fall back to the
        simple split.

    Input `func` may be the line-numbered form produced by parse_input_function
    (each line begins with "Line N: ..."). The numbering prefix is stripped
    BEFORE depth computation but PRESERVED in the returned block strings, so
    the orchestrator's later check prompt sees the original line numbers.
    """
    python_like = {"python"}
    if language.lower() in python_like:
        return _split_simple(func, granularity)

    raw_lines = func.strip().split("\n")
    total = len(raw_lines)
    if total <= granularity:
        return [func.strip()]

    # Strip "Line N: " prefix for brace-depth computation; keep raw_lines for output.
    stripped_lines: list[str] = []
    for line in raw_lines:
        if line.startswith("Line "):
            colon = line.find(":", 5)
            if colon != -1:
                line = line[colon + 1:].lstrip()
        stripped_lines.append(line)

    depths = compute_brace_depth_per_line(stripped_lines)

    entry_depth = depths[0] if total > 0 else 0
    if entry_depth == 0:
        entry_depth = next((d for d in depths if d > 0), 0)
    if entry_depth == 0:
        # Fallback for sources where braces are never opened.
        return _split_simple(func, granularity)

    blocks: list[str] = []
    i = 0
    while i < total:
        remaining = total - i
        if remaining <= granularity * 2:
            blocks.append("\n".join(raw_lines[i:]))
            break
        target = i + granularity
        split_point = -1
        for j in range(target, total):
            if depths[j] == entry_depth:
                split_point = j
                break
        if split_point == -1:
            blocks.append("\n".join(raw_lines[i:]))
            break
        blocks.append("\n".join(raw_lines[i:split_point + 1]))
        i = split_point + 1
    return blocks


def has_terminating_statement(block: str, language: str) -> bool:
    """True iff `block` contains any control-flow-ending statement.

    Verbatim port of `_has_terminating_statement` in reasoner.py.
    """
    pattern = _TERMINATING_PATTERNS.get(language.lower(), _GENERIC_TERMINATING_PATTERN)
    return re.search(pattern, block) is not None


def _detect_language_from_path(path: str) -> str | None:
    base = os.path.basename(path)
    if "." not in base:
        return None
    ext = base.rsplit(".", 1)[1].lower()
    return _EXT_TO_LANG.get(ext)


def _format_knowledge_text(knowledge_map) -> str:
    """Render the [INFO] knowledge map (FunctionSpecMap) back into a string the
    LLM prompts can paste verbatim. Falls back to '' if the map is empty.
    """
    if knowledge_map is None:
        return ""
    text = str(knowledge_map).strip()
    return text


def decompose(function_path: str, language: str | None = None,
              granularity: int = DEFAULT_GRANULARITY) -> dict:
    # Resolve language
    if language is None:
        language = _detect_language_from_path(function_path)
        if language is None:
            raise SystemExit(
                f"[block_decompose] cannot detect language from '{function_path}' "
                f"and no --language passed."
            )

    # Reuse the existing parser to extract func source, [SPEC], [INFO]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from parser import parse_input_function  # type: ignore
    except ImportError as e:
        raise SystemExit(f"[block_decompose] cannot import parser.py: {e}")

    try:
        func, nl_spec, knowledge = parse_input_function(function_path)
    except FileNotFoundError:
        raise SystemExit(f"[block_decompose] no such file: {function_path}")

    pre_condition, spec_post_condition = parse_spec_conditions(nl_spec or "")
    spec_present = bool(pre_condition and spec_post_condition)

    block_strs = split_into_blocks(func, language, granularity)
    last_idx = len(block_strs) - 1
    blocks = [
        {
            "index": i,
            "source": block,
            "has_terminating_stmt": has_terminating_statement(block, language),
            "is_last_block": i == last_idx,
        }
        for i, block in enumerate(block_strs)
    ]

    return {
        "function": os.path.abspath(function_path),
        "language": language,
        "granularity": granularity,
        "spec_present": spec_present,
        "spec_pre_condition": pre_condition or "",
        "spec_post_condition": spec_post_condition or "",
        "knowledge_text": _format_knowledge_text(knowledge),
        "func_source": func,
        "block_count": len(blocks),
        "blocks": blocks,
        "max_spc_iter": MAX_SPC_ITER,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--function", required=True,
                    help="absolute path to a function file under extracted_functions/")
    ap.add_argument("--language", default=None,
                    help=f"language tag; auto-detected from file extension if omitted "
                         f"(supported: {', '.join(sorted(set(_EXT_TO_LANG.values())))})")
    ap.add_argument("--granularity", type=int, default=DEFAULT_GRANULARITY,
                    help=f"target block size in lines (default {DEFAULT_GRANULARITY})")
    args = ap.parse_args()

    result = decompose(args.function, args.language, args.granularity)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())


# Output JSON schema (one object on stdout):
#
# {
#   "function": "<absolute path>",
#   "language": "rust" | "c" | ...,
#   "granularity": 40,
#   "spec_present": true | false,        # false if Pre/Post markers missing
#   "spec_pre_condition": "<text>",
#   "spec_post_condition": "<text>",
#   "knowledge_text": "<rendered [INFO] block; '' if absent>",
#   "func_source": "Line 1: ...\nLine 2: ...\n...",
#   "block_count": <int>,
#   "blocks": [
#     {
#       "index": 0,
#       "source": "Line 1: ...\nLine N: ...",
#       "has_terminating_stmt": true | false,
#       "is_last_block": true | false
#     },
#     ...
#   ],
#   "max_spc_iter": 5                     # retry budget for malformed LLM output
# }
