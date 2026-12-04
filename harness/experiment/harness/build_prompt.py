"""
build_prompt.py

Deterministic assembler for cell-specific AGENTS.md files.

Given a cell-fold specification (task, metric, reasoning, fold), concatenates
the prompt components into a single AGENTS.md and writes it to the target
directory. Also appends a row to prompts/registry.csv recording the full
experimental condition (task, metric, reasoning, fold) plus the SHA of every
component used.

Reasoning is recorded in the registry but NOT inserted into AGENTS.md
itself. It is operationalized via the agent runtime (for example, Codex model_reasoning_effort or Claude Code --effort), set by the orchestrator that launches the agent.

Fold is recorded in the registry but also not inserted into AGENTS.md;
the agent only ever sees its discovery split, never the fold index, so
exposing the fold index would be at best uninformative and at worst a
leakage signal.

Usage (from experiment/):
    python harness/build_prompt.py \\
        --task t1 --metric wauc --reasoning low --fold 0 \\
        --out models/codex__timestep__wauc__low__0/AGENTS.md

Component layout under prompts/:

    prompts/
    ├── stable/
    │   ├── role.md
    │   ├── domain.md
    │   └── constraints.md
    ├── factorial/
    │   ├── task_t1.md           (or task_t2.md)
    │   ├── metric_wauc.md       (or metric_mri.md, metric_kl6.md, metric_dld.md)
    │   └── process.md
    └── output_contract/
        └── task1.md             (or task2.md)
"""

import argparse
import csv
import datetime as dt
import hashlib
from pathlib import Path

PROMPTS_DIR = Path("prompts")
REGISTRY_PATH = PROMPTS_DIR / "registry.csv"

TASKS = {"t1", "t2"}
METRICS_BY_TASK = {
    "t1": {"wauc", "mri"},
    "t2": {"kl6", "dld"},
}
REASONING_LEVELS = {"low", "medium", "high", "xhigh", "max"}

SEP = "\n\n---\n\n"

# Slot names used in the registry. Note: we use task_slot/metric_slot rather
# than task/metric to avoid colliding with the top-level task/metric columns.
SLOT_ORDER = (
    "role", "domain", "constraints",
    "task_slot", "metric_slot", "process",
    "output_contract",
)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def load_component(rel_path: str) -> tuple[str, str]:
    full = PROMPTS_DIR / rel_path
    if not full.exists():
        raise FileNotFoundError(f"Missing prompt component: {full}")
    return full.read_text(), file_sha256(full)


def assemble(task: str, metric: str) -> tuple[str, dict]:
    if task not in TASKS:
        raise ValueError(f"task must be one of {sorted(TASKS)}; got {task!r}")
    if metric not in METRICS_BY_TASK[task]:
        raise ValueError(
            f"metric for task {task!r} must be one of "
            f"{sorted(METRICS_BY_TASK[task])}; got {metric!r}"
        )

    components = [
        ("stable/role.md",                     "role"),
        ("stable/domain.md",                   "domain"),
        ("stable/constraints.md",              "constraints"),
        (f"factorial/task_{task}.md",          "task_slot"),
        (f"factorial/metric_{metric}.md",      "metric_slot"),
        ("factorial/process.md",               "process"),
        (f"output_contract/task{task[-1]}.md", "output_contract"),
    ]

    parts = []
    hashes = {}
    for rel_path, slot in components:
        text, h = load_component(rel_path)
        parts.append(text.strip())
        hashes[slot] = (rel_path, h)

    assembled = SEP.join(parts) + "\n"
    return assembled, hashes


def append_registry(cell_id, task, metric, reasoning, fold, hashes, out_path):
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    new_file = not REGISTRY_PATH.exists()
    fields = [
        "timestamp", "cell_id",
        "task", "metric", "reasoning", "fold",
        "out_path",
    ] + [
        f"{slot}__{key}"
        for slot in SLOT_ORDER
        for key in ("path", "sha")
    ]
    row = {
        "timestamp":  dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "cell_id":    cell_id,
        "task":       task,
        "metric":     metric,
        "reasoning":  reasoning,
        "fold":       fold,
        "out_path":   str(out_path),
    }
    for slot, (path, h) in hashes.items():
        row[f"{slot}__path"] = path
        row[f"{slot}__sha"] = h
    with REGISTRY_PATH.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new_file:
            w.writeheader()
        w.writerow(row)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--task",      required=True, choices=sorted(TASKS))
    p.add_argument("--metric",    required=True,
                   help="Optimization metric. Allowed values depend on --task: "
                        "{wauc, mri} for t1; {kl6, dld} for t2.")
    p.add_argument("--reasoning", required=True,
                   choices=sorted(REASONING_LEVELS),
                   help="Agent reasoning/effort label. Recorded in registry; "
                        "NOT inserted into AGENTS.md (runtime-only).")
    p.add_argument("--fold",      required=True, type=int,
                   help="Held-out fold index (0..K-1). Recorded in registry; "
                        "NOT inserted into AGENTS.md.")
    p.add_argument("--out",       required=True, type=Path,
                   help="Where to write AGENTS.md.")
    p.add_argument("--cell-id",   default=None,
                   help="Optional cell id for the registry. Defaults to the "
                        "parent directory name of --out.")
    args = p.parse_args()

    if args.fold < 0:
        raise SystemExit(f"--fold must be non-negative; got {args.fold}")

    text, hashes = assemble(args.task, args.metric)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text)

    cell_id = args.cell_id or args.out.parent.name
    append_registry(
        cell_id=cell_id,
        task=args.task, metric=args.metric,
        reasoning=args.reasoning, fold=args.fold,
        hashes=hashes, out_path=args.out,
    )
    print(f"Wrote {args.out} ({len(text)} chars). Registry updated.")


if __name__ == "__main__":
    main()
