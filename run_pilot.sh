#!/usr/bin/env bash
# Deng replication pilot runner — Claude-only. RETRY of the 6 fold-2 GIVEUP cells on account custom.anthropic (Omid approved 2026-12-03).
# Resumable: cells already scored in master_results.csv are skipped.
# Ceiling: cumulative account-1 retry spend (tmp/acct1_spend.txt) must stay
# under tmp/credit_ceiling_1.txt; checked at whole-cell boundaries only.
set -u
ROOT=$HOME/workspace/deng-replication
EXP=$ROOT/fork/experiment
PROG=$ROOT/tmp/pilot_progress.log
SPEND=$ROOT/tmp/acct1_spend.txt
CEILF=$ROOT/tmp/credit_ceiling_1.txt
mkdir -p "$ROOT/tmp"
[ -f "$SPEND" ] || echo "0" > "$SPEND"
[ -f "$CEILF" ] || echo "30.00" > "$CEILF"

source "$ROOT/venv/bin/activate"
export PATH=$ROOT/tools/node_modules/.bin:$PATH
export ANTHROPIC_API_KEY=$(python3 -c "import sys; sys.path.insert(0,'/opt/muse/skills/custom-connector-setup/bin'); from dynamic_credentials import dynamic_credential_entry; print(dynamic_credential_entry('custom.anthropic','access_token')['surrogate'])")
cd "$EXP"

log() { echo "$(date -u +%FT%TZ) $*" >> "$PROG"; }
cum() { python3 -c "print(sum(float(l.split()[0]) for l in open('$SPEND') if l.strip()))" 2>/dev/null || echo 0; }
ceil() { cat "$CEILF"; }
scored() { grep -q "^$1,claude-code,timestep,wauc,$2,$3,weighted_auc" results/master_results.csv; }

run_cell() { # effort regime fold rep
  local effort=$1 regime=$2 fold=$3 rep=$4
  local cid="claude-code__timestep__wauc__${effort}__${fold}"
  [ "$regime" = "partial" ] && cid="${cid}__partial"
  cid="${cid}__r${rep}"
  if scored "$cid" "$effort" "$fold"; then log "SKIP $cid (already scored)"; return 0; fi
  # Agent finished but evaluation never ran (runner died mid-eval): the
  # launcher refuses to rerun over existing artifacts, so score directly.
  if [ -f "models/$cid/outputs/predict.py" ]; then
    log "EVAL-ONLY $cid (agent artifacts exist, no master row)"
    python harness/evaluate.py --run-dir "models/$cid" > "$ROOT/tmp/eval_${cid}.log" 2>&1
    if scored "$cid" "$effort" "$fold"; then
      local wauc2; wauc2=$(grep "^$cid,claude-code,timestep,wauc" results/master_results.csv | grep weighted_auc | awk -F, '{print $7}')
      log "DONE $cid (eval-only) wauc=$wauc2 cum=$(cum)"; return 0
    fi
    log "EVAL-ONLY-FAIL $cid; falling through to agent rerun"
  fi
  local c_before; c_before=$(cum); local cl; cl=$(ceil)
  if python3 -c "exit(0 if $c_before >= $cl else 1)"; then
    log "CEILING STOP before $cid (cum=$c_before ceiling=$cl)"; echo "CEILING" > "$ROOT/tmp/PILOT_STOPPED"; exit 0
  fi
  local args=(--task t1 --metric wauc --reasoning "$effort" --fold "$fold" --rep "$rep")
  [ "$regime" = "partial" ] && args+=(--partial)
  local attempt=1
  while [ $attempt -le 2 ]; do
    log "RUN $cid attempt=$attempt cum_before=$c_before"
    AGENT=claude-code bash orchestrator/launch_cell.sh "${args[@]}" > "$ROOT/tmp/run_${cid}.log" 2>&1 < /dev/null
    # charge account 2: latest metadata row for this cell, deduped by
    # run_id+start_iso so a retried attempt over the same row is not
    # charged twice (the launcher refuses over existing artifacts, so a
    # retry may re-read the same metadata row)
    local row; row=$(grep "^$cid," results/runs_metadata.csv | tail -1)
    local cost; cost=$(echo "$row" | awk -F, '{print $13}')
    local key; key="$cid|$(echo "$row" | awk -F, '{print $7}')"
    if [ -n "$cost" ] && ! grep -qxF "$key" "$ROOT/tmp/acct1_charged.txt" 2>/dev/null; then
      echo "$cost $cid attempt$attempt" >> "$SPEND"
      echo "$key" >> "$ROOT/tmp/acct1_charged.txt"
    fi
    if scored "$cid" "$effort" "$fold"; then
      local wauc; wauc=$(grep "^$cid,claude-code,timestep,wauc" results/master_results.csv | grep weighted_auc | awk -F, '{print $7}')
      log "DONE $cid cost=$cost wauc=$wauc cum=$(cum)"; return 0
    fi
    log "FAIL $cid attempt=$attempt cost=$cost"
    attempt=$((attempt+1))
  done
  log "GIVEUP $cid after 2 attempts"
  return 0
}

log "RUNNER START pid=$$ ceiling=$(ceil)"
# Phase W1: rep 1 remaining cells
for spec in "medium full 1" "medium full 2" "medium partial 0" "medium partial 1" "medium partial 2" \
            "high full 1" "high full 2" "high partial 0" "high partial 1" "high partial 2"; do
  run_cell $spec 1
done
log "PHASE W1 COMPLETE cum=$(cum)"
# Phase PROBE: subgrid folds {0,1} x regimes x rungs, reps 2,3
for rep in 2 3; do
  for spec in "medium full 0" "medium full 1" "medium partial 0" "medium partial 1" \
              "high full 0" "high full 1" "high partial 0" "high partial 1"; do
    run_cell $spec $rep
  done
done
log "PHASE PROBE COMPLETE cum=$(cum)"
# Phase COMPLETE: fold 2 cells, reps 2,3
for rep in 2 3; do
  for spec in "medium full 2" "medium partial 2" "high full 2" "high partial 2"; do
    run_cell $spec $rep
  done
done
log "ALL PHASES COMPLETE cum=$(cum)"
echo "done $(date -u +%FT%TZ) cum=$(cum)" > "$ROOT/tmp/PILOT_DONE"
