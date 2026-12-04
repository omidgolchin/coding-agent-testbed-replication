#!/usr/bin/env bash
# launch_cell.sh
#
# End-to-end runner for one STARF cell-fold:
#   1. Build the cell-specific AGENTS.md.
#   2. Provision the workspace with discovery-only data.
#   3. Launch coding agent: Codex or Claude Code.
#   4. Record metadata, including token/cost info when available.
#   5. For Task 2: run simulations.
#   6. Evaluate and append to master_results.csv.
#
# Usage, Codex:
#   bash orchestrator/launch_cell.sh \
#       --task t2 --metric kl6 --reasoning xhigh --fold 0
#
# Usage, Claude Code with Opus 4.7:
#   AGENT=claude-code CLAUDE_MODEL=claude-opus-4-7 \
#   bash orchestrator/launch_cell.sh \
#       --task t2 --metric kl6 --reasoning max --fold 0
#
# Usage, with halved discovery data (partial):
#   bash orchestrator/launch_cell.sh \
#       --task t2 --metric kl6 --reasoning high --fold 0 --partial
#
# Environment variables:
#   AGENT                  codex | claude-code       default: codex
#   N_SEEDS                Task 2 sim seeds          default: 100
#   N_SIMS_MIN             Task 2 eval min           default: ceil(0.9 * heldout_sessions * N_SEEDS)
#   PER_CALL_TIMEOUT       Task 2 sim timeout        default: 60
#   CLAUDE_MODEL           Claude model              default: claude-opus-4-7
#   CLAUDE_PERMISSION_MODE Claude permissions        default: acceptEdits
#   CLAUDE_ALLOWED_TOOLS   Claude tool allow-list,
#                          SPACE-separated           default: Read Write Edit Bash Grep Glob Task TodoWrite NotebookEdit
#   CLAUDE_GRACE_AFTER_RESULT  Seconds after the agent emits its terminal
#                              `result` stream event before the watcher
#                              SIGTERMs claude if it hasn't exited.   default: 30
#   CODEX_MODEL            Optional Codex model      default: unset
#
# Notes:
#   - Run from anywhere; the script cd's to the project root.
#   - Does not create or activate a venv. Activate your intended conda/venv first.
#   - For Codex, --reasoning maps to model_reasoning_effort.
#   - For Claude Code, --reasoning maps to --effort.
#   - For Claude Code, --permission-mode acceptEdits only auto-approves edits;
#     CLAUDE_ALLOWED_TOOLS is passed to the variadic --allowedTools flag so Bash
#     and other tool calls don't block in non-interactive print mode.
#   - --partial halves discovery data the AGENT sees. Held-out side and the
#     evaluator's view of population statistics are unchanged, so partial and
#     full cells with the same (task, metric, reasoning, fold) are directly
#     comparable.

set -euo pipefail

# ---- Parse args ----
AGENT="${AGENT:-codex}"

TASK=""
METRIC=""
REASONING=""
FOLD=""
FORCE=0
PARTIAL=0
REP=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --task)      TASK="$2";      shift 2 ;;
        --metric)    METRIC="$2";    shift 2 ;;
        --reasoning) REASONING="$2"; shift 2 ;;
        --fold)      FOLD="$2";      shift 2 ;;
        --force)     FORCE=1;        shift ;;
        --partial)   PARTIAL=1;      shift ;;
        --rep)       REP="$2";       shift 2 ;;
        -h|--help)
            sed -n '1,100p' "$0"
            exit 0
            ;;
        *) echo "Unknown arg: $1" >&2; exit 1 ;;
    esac
done

if [[ -z "$TASK" || -z "$METRIC" || -z "$REASONING" || -z "$FOLD" ]]; then
    echo "Usage: $0 --task t1|t2 --metric <m> --reasoning low|medium|high|xhigh|max --fold <N> [--partial] [--force]" >&2
    exit 1
fi

case "$TASK" in
    t1) TASK_HUMAN="timestep" ;;
    t2) TASK_HUMAN="abm" ;;
    *) echo "Bad --task: $TASK (expected t1 or t2)" >&2; exit 1 ;;
esac

case "$AGENT" in
    codex|claude-code|claude) ;;
    *) echo "Bad AGENT=$AGENT (expected codex or claude-code)" >&2; exit 1 ;;
esac

# Normalize agent label.
if [[ "$AGENT" == "claude" ]]; then
    AGENT="claude-code"
fi

# ---- Locate project root ----
SCRIPT_PATH="$(readlink -f "$0")"
ROOT="$(dirname "$(dirname "$SCRIPT_PATH")")"
cd "$ROOT"

# ---- Build CELL_ID (with optional __partial suffix) ----
CELL_ID="${AGENT}__${TASK_HUMAN}__${METRIC}__${REASONING}__${FOLD}"
if [[ "$PARTIAL" -eq 1 ]]; then
    CELL_ID="${CELL_ID}__partial"
fi
# Fork change (the ONLY fork change): --rep <k> suffixes the cell id with
# __r<k> so replicate runs of the same cell get distinct directories
# instead of colliding / requiring --force (which deletes the prior run).
if [[ -n "$REP" ]]; then
    if ! [[ "$REP" =~ ^[0-9]+$ ]] || [[ "$REP" -lt 1 ]]; then
        echo "Bad --rep: $REP (expected a positive integer)" >&2; exit 1
    fi
    CELL_ID="${CELL_ID}__r${REP}"
fi
CELL_DIR="models/${CELL_ID}"

# ---- Task 2 runtime settings ----
N_SEEDS="${N_SEEDS:-100}"
PER_CALL_TIMEOUT="${PER_CALL_TIMEOUT:-60}"
N_SIMS_MIN="${N_SIMS_MIN:-}"

# ---- Agent settings ----
CLAUDE_MODEL="${CLAUDE_MODEL:-claude-opus-4-7}"
CLAUDE_PERMISSION_MODE="${CLAUDE_PERMISSION_MODE:-acceptEdits}"
# NOTE: space-separated, NOT comma-separated. Each tool name becomes its own
# argv entry when passed to --allowedTools (a variadic flag).
CLAUDE_ALLOWED_TOOLS="${CLAUDE_ALLOWED_TOOLS:-Read Write Edit Bash Grep Glob Task TodoWrite NotebookEdit}"
CLAUDE_GRACE_AFTER_RESULT="${CLAUDE_GRACE_AFTER_RESULT:-30}"
CODEX_MODEL="${CODEX_MODEL:-}"

# ---- Basic executable checks ----
if [[ "$AGENT" == "codex" ]]; then
    command -v codex >/dev/null 2>&1 || { echo "codex command not found" >&2; exit 127; }
elif [[ "$AGENT" == "claude-code" ]]; then
    command -v claude >/dev/null 2>&1 || { echo "claude command not found" >&2; exit 127; }
fi

# ---- Print run config ----
echo "=========================================================="
echo "Cell:        $CELL_ID"
echo "Root:        $ROOT"
echo "Agent:       $AGENT"
echo "Task:        $TASK"
echo "Metric:      $METRIC"
echo "Reasoning:   $REASONING"
echo "Fold:        $FOLD"
echo "Regime:      $([[ "$PARTIAL" -eq 1 ]] && echo "partial (single non-held-out fold)" || echo "full (all non-held-out folds)")"
if [[ "$TASK" == "t2" ]]; then
    echo "N_SEEDS:     $N_SEEDS"
    echo "Timeout:     ${PER_CALL_TIMEOUT}s"
fi
if [[ "$AGENT" == "codex" ]]; then
    echo "Codex model: ${CODEX_MODEL:-default}"
fi
if [[ "$AGENT" == "claude-code" ]]; then
    echo "Claude model:           $CLAUDE_MODEL"
    echo "Claude effort:          $REASONING"
    echo "Claude permission mode: $CLAUDE_PERMISSION_MODE"
    echo "Claude allowed tools:   $CLAUDE_ALLOWED_TOOLS"
    echo "Claude grace-after-result: ${CLAUDE_GRACE_AFTER_RESULT}s"
fi
echo "=========================================================="

# ---- Refuse stale dirs unless --force ----
if [[ -d "$CELL_DIR" && "$FORCE" -eq 0 ]]; then
    if [[ -e "$CELL_DIR/outputs/predict.py" || -e "$CELL_DIR/outputs/abm_run.py" || -d "$CELL_DIR/simulated_sessions" ]]; then
        echo "Existing run artifacts found in $CELL_DIR." >&2
        echo "Use --force to remove and rerun, or archive/remove the directory manually." >&2
        exit 2
    fi
fi

if [[ "$FORCE" -eq 1 && -d "$CELL_DIR" ]]; then
    echo "Removing existing cell directory under --force: $CELL_DIR"
    rm -rf "$CELL_DIR"
fi

# ---- 1. Build prompt ----
echo
echo "[1/6] Building prompt..."
python harness/build_prompt.py \
    --task "$TASK" \
    --metric "$METRIC" \
    --reasoning "$REASONING" \
    --fold "$FOLD" \
    --out "$CELL_DIR/AGENTS.md" \
    --cell-id "$CELL_ID"

# ---- 2. Provision workspace ----
echo
echo "[2/6] Provisioning workspace..."
PROVISION_ARGS=(--cell-dir "$CELL_DIR" --fold "$FOLD" --task "$TASK" --force)
if [[ "$PARTIAL" -eq 1 ]]; then
    PROVISION_ARGS+=(--partial)
fi
python harness/provision_workspace.py "${PROVISION_ARGS[@]}"

mkdir -p "$CELL_DIR/logs"

# ---- 3. Launch agent ----
echo
echo "[3/6] Launching agent..."

START_ISO=$(date -u +%Y-%m-%dT%H:%M:%S+00:00)
START_EPOCH=$(date +%s)
SESSION_LOG="$CELL_DIR/logs/agent_session.log"

pushd "$CELL_DIR" >/dev/null
set +e

if [[ "$AGENT" == "codex" ]]; then
    CODEX_CMD=(codex exec --skip-git-repo-check --sandbox workspace-write -c "model_reasoning_effort=$REASONING")
    if [[ -n "$CODEX_MODEL" ]]; then
        CODEX_CMD+=(-m "$CODEX_MODEL")
    fi
    CODEX_CMD+=("Begin the research project as described in AGENTS.md.")

    {
        echo "AGENT_RUNTIME=codex"
        echo "CODEX_REASONING_EFFORT=$REASONING"
        echo "CODEX_MODEL=${CODEX_MODEL:-default}"
        echo "WORKDIR=$(pwd)"
        echo "START_ISO=$START_ISO"
        echo "---- agent output begins ----"
        "${CODEX_CMD[@]}"
    } 2>&1 | tee logs/agent_session.log
    EXIT_CODE=${PIPESTATUS[0]}

elif [[ "$AGENT" == "claude-code" ]]; then
    # --allowedTools is variadic (consumes multiple following args until the
    # next -flag). Split the space-separated env var into a bash array, then
    # expand it as positional values for the flag. The trailing -- terminates
    # option parsing so the prompt isn't swallowed as an extra tool name.
    read -ra CLAUDE_ALLOWED_TOOLS_ARR <<< "$CLAUDE_ALLOWED_TOOLS"

    CLAUDE_CMD=(claude -p
        --model "$CLAUDE_MODEL"
        --effort "$REASONING"
        --permission-mode "$CLAUDE_PERMISSION_MODE"
        --output-format stream-json
        --verbose
        --allowedTools "${CLAUDE_ALLOWED_TOOLS_ARR[@]}"
        --
        "Begin the research project as described in AGENTS.md.")

    # Write the launcher's header to terminal and to the log. Short pipeline,
    # no hang risk — the brace group exits immediately.
    {
        echo "AGENT_RUNTIME=claude-code"
        echo "CLAUDE_MODEL=$CLAUDE_MODEL"
        echo "CLAUDE_EFFORT=$REASONING"
        echo "CLAUDE_PERMISSION_MODE=$CLAUDE_PERMISSION_MODE"
        echo "CLAUDE_ALLOWED_TOOLS=$CLAUDE_ALLOWED_TOOLS"
        echo "WORKDIR=$(pwd)"
        echo "START_ISO=$START_ISO"
        echo "---- agent output begins ----"
    } 2>&1 | tee logs/agent_session.log

    # Run claude as a backgrounded process. Process substitution gives us
    # live terminal output + the log file. We wait on claude's PID so the
    # launcher does not depend on every fd-inheriting child closing the pipe.
    "${CLAUDE_CMD[@]}" < /dev/null > >(tee -a logs/agent_session.log) 2>&1 &
    CLAUDE_PID=$!

    # ---- Watcher: handle the "claude wrote `result` but did not exit" hang.
    # The stream-json `"type":"result"` event is, per the CLI contract, the
    # terminal event of a successful run. On long runs we have observed claude
    # emit this event and then never close its stdout / never return from its
    # main loop. The watcher polls the log file for that event, grants a grace
    # period for a clean exit, then SIGTERMs the CLI. `wait "$CLAUDE_PID"`
    # below then returns naturally, and the launcher proceeds to step 4.
    WATCHER_PID=""
    (
        while kill -0 "$CLAUDE_PID" 2>/dev/null; do
            if grep -q '"type":"result"' logs/agent_session.log 2>/dev/null; then
                echo "[watcher] saw result event; granting ${CLAUDE_GRACE_AFTER_RESULT}s grace" >&2
                sleep "$CLAUDE_GRACE_AFTER_RESULT"
                if kill -0 "$CLAUDE_PID" 2>/dev/null; then
                    echo "[watcher] claude still alive after grace; SIGTERM" >&2
                    kill -TERM "$CLAUDE_PID" 2>/dev/null
                    sleep 10
                    if kill -0 "$CLAUDE_PID" 2>/dev/null; then
                        echo "[watcher] SIGTERM ignored; SIGKILL" >&2
                        kill -KILL "$CLAUDE_PID" 2>/dev/null
                    fi
                fi
                exit 0
            fi
            sleep 2
        done
    ) &
    WATCHER_PID=$!

    # ---- SIGINT trap: keep Ctrl+C recoverable.
    # Without this, bash's `wait` builtin would propagate SIGINT and exit the
    # script, skipping steps 4-6. With the trap, Ctrl+C sends SIGTERM to claude
    # and to the watcher, then `wait` returns and the launcher records the
    # interruption in metadata before exiting non-zero (which still breaks any
    # `&&` chain you have at the shell level — desired behavior).
    INTERRUPTED=0
    trap 'echo "[launcher] SIGINT received; terminating claude (PID $CLAUDE_PID)"; \
          kill -TERM "$CLAUDE_PID" 2>/dev/null; \
          [[ -n "$WATCHER_PID" ]] && kill "$WATCHER_PID" 2>/dev/null; \
          INTERRUPTED=1' INT

    wait "$CLAUDE_PID"
    EXIT_CODE=$?

    trap - INT

    # Clean up watcher (idempotent: usually already exited, but kill harmless
    # either way under `set +e` and 2>/dev/null).
    if [[ -n "$WATCHER_PID" ]]; then
        kill "$WATCHER_PID" 2>/dev/null
        wait "$WATCHER_PID" 2>/dev/null
    fi

    # If the user interrupted but claude happened to write a clean result
    # event before our SIGTERM landed, rewrite the exit code so the run is
    # logged as interrupted rather than successful. Steps 5-6 will be skipped.
    if [[ "$INTERRUPTED" -eq 1 && "$EXIT_CODE" -eq 0 ]]; then
        EXIT_CODE=130
    fi

    # If the watcher killed claude (SIGTERM after a clean `result` event),
    # treat the run as successful. The agent's submission is intact in
    # outputs/; the kill was just to unblock the launcher.
    # Uses json.loads on log lines (NOT regex) to avoid two failure modes:
    # whitespace sensitivity and cross-event substring collisions.
    LAST_RESULT_SUCCESS=$(python3 - <<'PY_INNER'
import json
last_result = None
try:
    with open("logs/agent_session.log") as fh:
        for line in fh:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "result":
                last_result = ev
except OSError:
    pass
print("1" if last_result and last_result.get("subtype") == "success" else "0")
PY_INNER
)

    if [[ "$INTERRUPTED" -eq 0 ]] && \
       [[ "$LAST_RESULT_SUCCESS" == "1" ]] && \
       { [[ "$EXIT_CODE" -eq 143 ]] || [[ "$EXIT_CODE" -eq 137 ]]; }; then
        echo "[launcher] watcher terminated claude after successful result; treating as exit 0"
        EXIT_CODE=0
    fi

    # Brief pause to let the process-substitution tee flush the tail of its
    # buffer to the log file before step 4 reads it. Do NOT use bare `wait`
    # here — that can hang if a forked child still holds stdout open.
    sleep 5
fi

set -e
popd >/dev/null

END_ISO=$(date -u +%Y-%m-%dT%H:%M:%S+00:00)
END_EPOCH=$(date +%s)
WALL_SECONDS=$((END_EPOCH - START_EPOCH))

echo
echo "Agent finished: exit=$EXIT_CODE wall=${WALL_SECONDS}s"

# ---- 4. Record metadata ----
echo
echo "[4/6] Recording metadata..."
python harness/record_run_metadata.py \
    --cell-id "$CELL_ID" \
    --agent "$AGENT" \
    --task "$TASK" \
    --metric "$METRIC" \
    --reasoning "$REASONING" \
    --fold "$FOLD" \
    --start-iso "$START_ISO" \
    --end-iso "$END_ISO" \
    --wall-seconds "$WALL_SECONDS" \
    --exit-code "$EXIT_CODE" \
    --session-log "$SESSION_LOG"

if [[ "$EXIT_CODE" -ne 0 ]]; then
    echo "Agent exited non-zero ($EXIT_CODE); skipping simulation/evaluation."
    exit "$EXIT_CODE"
fi

# ---- Required output checks ----
if [[ "$TASK" == "t1" && ! -f "$CELL_DIR/outputs/predict.py" ]]; then
    echo "Missing required Task 1 output: $CELL_DIR/outputs/predict.py" >&2
    exit 3
fi

if [[ "$TASK" == "t2" && ! -f "$CELL_DIR/outputs/abm_run.py" ]]; then
    echo "Missing required Task 2 output: $CELL_DIR/outputs/abm_run.py" >&2
    exit 3
fi

# ---- 5. Task 2 simulation ----
if [[ "$TASK" == "t2" ]]; then
    echo
    echo "[5/6] Running simulations..."

    rm -rf "$CELL_DIR/simulated_sessions"

    python harness/run_simulations.py \
        --run-dir "$CELL_DIR" \
        --fold "$FOLD" \
        --n-seeds "$N_SEEDS" \
        --per-call-timeout "$PER_CALL_TIMEOUT"

    if [[ -z "$N_SIMS_MIN" ]]; then
        N_HELDOUT_SESSIONS=$(
            python - <<PY
import pandas as pd
fold = int("$FOLD")
folds = pd.read_csv("data_master/folds.csv")
print(folds.loc[folds["fold"] == fold, "session"].nunique())
PY
        )
        TARGET_SIMS=$((N_HELDOUT_SESSIONS * N_SEEDS))
        N_SIMS_MIN=$(((TARGET_SIMS * 90 + 99) / 100))
    fi

    echo "Task 2 evaluation threshold N_SIMS_MIN=$N_SIMS_MIN"
else
    echo
    echo "[5/6] No simulation step for Task 1."
fi

# ---- 6. Evaluate ----
echo
echo "[6/6] Evaluating..."

if [[ "$TASK" == "t2" ]]; then
    python harness/evaluate.py \
        --run-dir "$CELL_DIR" \
        --n-sims-min "$N_SIMS_MIN"
else
    python harness/evaluate.py \
        --run-dir "$CELL_DIR"
fi

echo
echo "=========================================================="
echo "Cell complete: $CELL_ID"
echo "Session log:  $SESSION_LOG"
echo "Metadata:     results/runs_metadata.csv"
echo "Metrics:      results/master_results.csv"
echo "=========================================================="
