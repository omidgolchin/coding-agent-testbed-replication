#!/usr/bin/env python3
"""
record_run_metadata.py

Append one row to results/runs_metadata.csv recording the externally-observed
cost/token usage and exit status of an agent run.

This version intentionally preserves the OLD schema:

  run_id, agent, task, metric, reasoning, fold,
  start_iso, end_iso, wall_seconds, exit_code,
  tokens_input, tokens_output, usd_cost, session_log_path

For Codex CLI logs, Codex commonly reports only a total token count, e.g.

  tokens used
  97,116

Because the old schema has no tokens_total column, this total is stored in
`tokens_input` and `tokens_output` is left blank.

For Claude Code stream-json logs, the parser extracts the latest/cumulative
input_tokens, output_tokens, and total_cost_usd/cost values it can find.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any, Optional

RESULTS_DIR = Path("results")
METADATA_PATH = RESULTS_DIR / "runs_metadata.csv"

# Keep the old schema exactly.
FIELDS = [
    "run_id", "agent", "task", "metric", "reasoning", "fold",
    "start_iso", "end_iso", "wall_seconds", "exit_code",
    "tokens_input", "tokens_output", "usd_cost", "session_log_path",
]


def clean_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(str(value).replace(",", ""))
    except Exception:
        return None


def clean_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except Exception:
        return None


def blank_none(value: Any) -> str:
    return "" if value is None else str(value)


# ---------------------------------------------------------------------
# Codex parser
# ---------------------------------------------------------------------

def extract_tokens_codex(log_path: Path) -> dict:
    """
    Extract token info from Codex terminal log via regex.

    Codex usually gives total tokens only. To preserve the old CSV schema,
    store total tokens in tokens_input and leave tokens_output blank.
    """
    out = {"tokens_input": None, "tokens_output": None, "usd_cost": None}
    if not log_path.exists():
        return out

    text = log_path.read_text(errors="replace")

    patterns = [
        # Current common format:
        # tokens used
        # 97,116
        re.compile(r"tokens\s+used\s*\n\s*([\d,]+)", re.IGNORECASE),
        # One-line variants:
        # tokens used 97,116
        # tokens used: 97,116
        re.compile(r"tokens\s+used[:\s]+([\d,]+)", re.IGNORECASE),
        # Other possible variants:
        re.compile(r"total_tokens[=:\s]+([\d,]+)", re.IGNORECASE),
    ]

    for pat in patterns:
        matches = list(pat.finditer(text))
        if matches:
            total = clean_int(matches[-1].group(1))
            out["tokens_input"] = total
            return out

    return out


# ---------------------------------------------------------------------
# Claude Code parser
# ---------------------------------------------------------------------

def find_usage_dicts(obj: Any) -> list[dict]:
    """Recursively find usage-like dicts in a JSON object."""
    found: list[dict] = []

    if isinstance(obj, dict):
        usage = obj.get("usage")
        if isinstance(usage, dict):
            found.append(usage)

        # Some schemas may put usage-like fields at the top level.
        if any(k in obj for k in (
            "input_tokens", "output_tokens", "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )):
            found.append(obj)

        for v in obj.values():
            found.extend(find_usage_dicts(v))

    elif isinstance(obj, list):
        for v in obj:
            found.extend(find_usage_dicts(v))

    return found


def extract_tokens_claude_code(log_path: Path) -> dict:
    """
    Extract token info from Claude Code stream-json logs.

    Strategy:
    - Read each JSON line.
    - Prefer cumulative values from final/result-like events when present.
    - Otherwise keep the latest seen values.
    - If values appear only as per-message usage, summing can over/under-count
      depending on schema, so we do not blindly sum every usage block. We use
      the latest non-null cumulative-looking values.

    Output uses the old schema fields only: tokens_input, tokens_output, usd_cost.
    """
    out = {"tokens_input": None, "tokens_output": None, "usd_cost": None}
    if not log_path.exists():
        return out

    latest_input = None
    latest_output = None
    latest_usd = None

    # Keep separate final/result values if seen; they are preferred.
    result_input = None
    result_output = None
    result_usd = None

    with log_path.open("r", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue

            event_type = str(obj.get("type", "")).lower()
            is_result = event_type in {"result", "final", "done"}

            # Top-level cost fields commonly appear on final result events.
            usd = None
            for key in ("total_cost_usd", "cost_usd", "cost"):
                if key in obj:
                    usd = clean_float(obj.get(key))
                    if usd is not None:
                        break
            if usd is not None:
                latest_usd = usd
                if is_result:
                    result_usd = usd

            # Usage fields can appear at top level or nested.
            for usage in find_usage_dicts(obj):
                in_tok = clean_int(usage.get("input_tokens"))
                out_tok = clean_int(usage.get("output_tokens"))

                # Some versions may use camelCase.
                if in_tok is None:
                    in_tok = clean_int(usage.get("inputTokens"))
                if out_tok is None:
                    out_tok = clean_int(usage.get("outputTokens"))

                if in_tok is not None:
                    latest_input = in_tok
                    if is_result:
                        result_input = in_tok
                if out_tok is not None:
                    latest_output = out_tok
                    if is_result:
                        result_output = out_tok

    out["tokens_input"] = result_input if result_input is not None else latest_input
    out["tokens_output"] = result_output if result_output is not None else latest_output
    out["usd_cost"] = result_usd if result_usd is not None else latest_usd
    return out


# ---------------------------------------------------------------------
# Fallback parser for unknown agents
# ---------------------------------------------------------------------

def extract_tokens_generic(log_path: Path) -> dict:
    # Try Claude JSON first; if nothing found, try Codex regex.
    claude = extract_tokens_claude_code(log_path)
    if any(v is not None for v in claude.values()):
        return claude
    return extract_tokens_codex(log_path)


def append_row(row: dict) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not METADATA_PATH.exists()

    # This script preserves the old schema. If an old file exists, this header
    # should match. If it doesn't, fail loudly rather than corrupting the CSV.
    if METADATA_PATH.exists():
        with METADATA_PATH.open("r", newline="") as f:
            reader = csv.reader(f)
            try:
                existing_header = next(reader)
            except StopIteration:
                existing_header = []
        if existing_header and existing_header != FIELDS:
            raise RuntimeError(
                f"Existing {METADATA_PATH} has a different header.\n"
                f"Existing: {existing_header}\nExpected: {FIELDS}\n"
                "Archive or fix the file before appending."
            )

    with METADATA_PATH.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        w.writerow(row)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--cell-id", required=True)
    p.add_argument("--agent", default="codex")
    p.add_argument("--task", required=True)
    p.add_argument("--metric", required=True)
    p.add_argument("--reasoning", required=True)
    p.add_argument("--fold", required=True, type=int)
    p.add_argument("--start-iso", required=True)
    p.add_argument("--end-iso", required=True)
    p.add_argument("--wall-seconds", required=True, type=int)
    p.add_argument("--exit-code", required=True, type=int)
    p.add_argument("--session-log", required=True, type=Path)
    args = p.parse_args()

    agent_norm = args.agent.lower().replace("_", "-")
    if agent_norm == "codex":
        tok_info = extract_tokens_codex(args.session_log)
    elif agent_norm in {"claude", "claude-code", "claudecode"}:
        tok_info = extract_tokens_claude_code(args.session_log)
    else:
        tok_info = extract_tokens_generic(args.session_log)

    row = {
        "run_id": args.cell_id,
        "agent": args.agent,
        "task": args.task,
        "metric": args.metric,
        "reasoning": args.reasoning,
        "fold": args.fold,
        "start_iso": args.start_iso,
        "end_iso": args.end_iso,
        "wall_seconds": args.wall_seconds,
        "exit_code": args.exit_code,
        "tokens_input": blank_none(tok_info.get("tokens_input")),
        "tokens_output": blank_none(tok_info.get("tokens_output")),
        "usd_cost": blank_none(tok_info.get("usd_cost")),
        "session_log_path": str(args.session_log),
    }

    append_row(row)

    extracted = [k for k in ("tokens_input", "tokens_output", "usd_cost") if row[k] != ""]
    note = f"extracted: {', '.join(extracted)}" if extracted else "no token/cost info parsed"
    print(f"Appended to {METADATA_PATH} ({note})")


if __name__ == "__main__":
    main()
