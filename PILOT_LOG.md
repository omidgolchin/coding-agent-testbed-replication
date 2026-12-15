# Pilot log — Deng replication (Claude-only, frozen 2026-12-02)

Funding: Omid's second Anthropic account (`custom.anthropic-2`),
connected and ping-verified 2026-12-02. All pilot runs charge that
account. The first account's $50 credit is closed out at $18.54 spent
(Wave 0 + both probes) and is not used further.
Runner ceiling on account 2: $110.00 cumulative (whole-cell boundary
stops), held in tmp/credit_ceiling_2.txt so it can be raised live.

## Run order (34 new runs)
- Phase W1 (rep 1, remaining 10 cells): medium {full f1, full f2,
  partial f0–f2}, high {full f1, full f2, partial f0–f2}.
  (Already at rep 1: medium/full/f0, high/full/f0. The max/full/f0
  probe exists but the max rung is out of scope.)
- Phase PROBE (σ-probe): subgrid = folds {0,1} × regimes {full,
  partial} × rungs {medium, high} (8 cells), reps 2 and 3 (16 runs).
  This mirrors the freeze's Codex probe logic (fold-0/1 wording-matched
  cells first) mapped onto the Claude-only form; recorded here before
  any probe run started, per the preregistration's "subgrid fixed in
  the freeze" clause.
- Phase COMPLETE: remaining 4 cells (fold 2 × both regimes × both
  rungs), reps 2 and 3 (8 runs). End state: all 12 Claude cells at R=3.

## Failure handling (per preregistration)
A cell whose run produces no weighted_auc row gets ONE flagged
replacement attempt in-line; a second failure is logged and the runner
moves on (no stalls). Every attempt is appended to COST_LEDGER.csv by
the watchdog reconciliation and to tmp/pilot_progress.log live.

## Incident 2026-12-02 ~15:21Z — runner death mid-evaluation
- First runner (pid 13396) completed medium/full/fold1/rep1's agent run
  (605 s, $2.2559) but died before/without evaluation; no DONE line,
  no master_results row. Likely a runtime restart (same mode as the
  Wave 0 sentinel stall).
- Watchdog relaunched (pid 4202); its retry hit the launcher's
  stale-artifact refusal ("Existing run artifacts found... Use --force"),
  so the cell was marked GIVEUP after 2 instant attempts.
- Fixes: (1) run_cell now evaluates directly when predict.py exists
  but no master row; (2) spend charging deduped by run_id+start_iso —
  the retry had double-charged the same $2.2559 row (acct2_spend showed
  $4.51; corrected to $2.26 real spend). (3) medium__1__r1 scored by a
  manual evaluate.py run (see progress log). Note: the live runner
  instance holds the pre-fix function in memory; the fix applies from
  the next watchdog relaunch onward.

## Incident 2026-12-02 ~19:35Z — fourth runner death (watchdog relaunch #4)
- Runner pid 12314 died with high/partial/fold1/rep1 in flight; agent
  log shows API retries until 19:34:55Z then silence; no metadata row,
  so the cell restarts from scratch on relaunch (pid 5221, 20:26Z).
- Supervised-service switch investigated: `systemctl --user` fails
  ("Failed to connect to bus") — no user systemd manager in this VM,
  so the systemd route named after death #3 is NOT available here.
  The watchdog cron (runtime-managed, survives VM restarts) remains
  the supervision mechanism. Proposed mitigation: tighten watchdog
  cadence 30m → 15m (pending Omid's agreement).
- Progress at relaunch #4: 11 replicate rows scored, account-2 spend
  $19.53 of $110. Phase W1 nearly complete.

## Note 2026-12-03 00:28Z — relaunch #7, diagnosis refined
- high__0__r2 has restarted from scratch on every relaunch because
  each attempt's agent run dies with the VM before producing
  predict.py; the launcher then re-provisions and the agent restarts
  exploration. No agent hang found: the 21:25 attempt's agent log
  simply ends at 21:33Z (VM death), and the current attempt (pid 5404)
  is progressing normally. No 429/overload errors in the session log.
- The binding constraint is detection lag, not data loss: VM churn
  ~hourly + 30-min watchdog cadence + 45-min staleness threshold
  ≈ up to 1h idle per death. The 15-min tightening (offered to Omid)
  is the only available lever, since systemd is unavailable.

## Diagnosis 2026-12-03 01:57Z — why the runner keeps dying (Omid asked)
- /proc/stat btime = 2026-12-03T01:39:36Z; uptime 17 min; pid 1
  (systemd) and the hatch daemon both started 20:39 EST; process table
  contains nothing from before the boot. The VM itself is being
  REPLACED roughly every 50-70 minutes today (documented runtime
  behaviour: frequent deployments replace the VM and stop its
  processes; saved cron jobs are recovered, bare processes are not).
- Runner pid 11192 (started 01:27Z) died in the 01:39Z replacement,
  12 minutes in — the "dies within minutes" cases are replacements
  landing just after a relaunch, not a cell defect. No OOM evidence
  (dmesg clean), no orphaned agents, no API errors in session logs.
- Conclusion: nothing is wrong with the experiment or the harness.
  The pilot's weakness is architectural: a ~14h batch as one bare
  process on a ~1h-lifetime machine. Proposed fix (pending Omid):
  convert the watchdog into the DRIVER — a 15-min cron that runs ONE
  cell per invocation via a new `run_pilot.sh --next` mode, so each
  cell executes inside a runtime-managed run and a replacement costs
  at most one cell, with no detection lag.

## Diagnosis correction 2026-12-03 02:11Z — two death mechanisms, not one
- The 01:57Z diagnosis was half wrong. VM replacements are real
  (boot 01:39:36Z proved one), but the recent string of 1-2-min deaths
  on high__0__r2 was NOT them: btime is unchanged since 01:39Z, yet
  runner pid 3432 (watchdog-launched 02:04:41Z) died within ~1 min,
  agent session log frozen at 02:05:16Z.
- Smoking gun: `pgrep -f run_pilot.sh` returns the checker's own shell
  (self-match) — earlier "runner ALIVE" readings were false
  positives. A clean ps showed no runner, no launcher, no agent.
- Mechanism: the runtime reaps the process tree of a short-lived
  exec session when it ends. The watchdog's bare `nohup ... &` relaunch
  dies with its launching session (~1 min after launch). Fix verified:
  relaunched with `setsid nohup bash run_pilot.sh` (pid 4040, parent
  now pid 1) at 02:09Z — alive at 02:11Z, agent pid 4105 working,
  session log 35 -> 90 lines, last activity 02:10:49Z.
- Remaining fix: update the watchdog cron body's relaunch line to use
  setsid, and make its alive-check use ps with the bracket trick
  instead of bare pgrep -f. Pending Omid's approval (job-body edit).

## 2026-12-03 04:07Z — watchdog relaunch #10 + spend-accounting gap
- Runner pid 4040 (setsid, alive since 02:09Z) died; watchdog
  relaunched with setsid as pid 2738, verified alive, in EVAL-ONLY
  for high__1__partial__r2. Stayed silent per rule 4.
- ACCOUNTING GAP: high__1__partial__r2 cost $8.859 in
  runs_metadata.csv but NOT in tmp/acct2_spend.txt — the runner died
  before the RUN-path charge append, and the EVAL-ONLY path has no
  charge code. Ceiling checks under-report by $8.86 until PILOT_DONE
  reconciliation (true cumulative ~$49.00 vs $40.14 reported). DO NOT
  edit run_pilot.sh while the runner is live (bash reads it lazily);
  reconcile at completion from runs_metadata.csv, and consider adding
  the charge append to the EVAL-ONLY path only when the runner is
  stopped.

## 2026-12-03 05:21Z — relaunch #11 death, explained; manual recovery
- Runner #11 (pid 6063, setsid-launched by the 23:49 EST watchdog
  run) died ~1 min after launch, mid-EVAL-ONLY for
  high__1__partial__r2, eval log 0 bytes, no EVAL-ONLY-FAIL line.
  VM did NOT reboot (btime unchanged 03:49:39Z); dmesg is
  permission-denied so OOM cannot be confirmed from kernel logs;
  machine memory was 465 MB free at the time (rising pressure
  through the night: 1.0 GB free earlier, 465 MB now, no pilot
  processes running). evaluate.py itself is NOT the problem: run
  standalone from a tracked session it completed in 6.2 min,
  exit 0.
- Key discriminator: setsid runners launched from short-lived
  watchdog worker sessions die ~1 min after launch (#10, #11);
  setsid runners launched from a long-lived tracked exec
  session survive (pid 4040 lived until the 03:49Z VM reboot;
  pid 8096 alive 2:35+ and counting). So the remaining suspect is
  the runtime reaping the short-lived session's process tree —
  setsid does not escape it. The watchdog's relaunch path is
  therefore still broken for future deaths; its fix (launch via a
  background-tracked exec session, or run the runner in the
  foreground inside the worker's own long call) is proposed to
  Omid, not applied unilaterally.
- Recovery: evaluated high__1__partial__r2 manually —
  weighted_auc 0.711748626222122, row in master_results.csv;
  appended the $8.85944275 charge + dedupe key to the spend
  files (true cum $48.99902675 of $110); logged DONE (eval-only,
  manual). Relaunched the runner as pid 8096 (setsid, from a
  tracked session); it skipped scored cells and started
  medium__0__r3 at 05:18:11Z.

## 2026-12-03 06:23Z — relaunch #12 died the same way; manual recovery #2
- Watchdog relaunch #12 (pid 4213, setsid, 01:19 EST run) verified
  alive at launch, dead by 06:20Z — same ~1-min death as #10/#11.
  Confirms: watchdog-launched setsid runners do not survive;
  only runners launched from a long-lived tracked background session do.
- Manual relaunch pid 4346 (setsid, tracked session): alive 2:35+
  at 06:23Z, scored medium__1__partial__r3 via EVAL-ONLY
  (wauc 0.6003784735725372, cum $52.90325275), now on high__0__r3.
  W1 + W2 complete; W3 (R=3) in progress. Spend $52.90 of $110.

## 2026-12-03 08:10Z — relaunch #13 died the same way; manual recovery #3
- Watchdog relaunch #13 (pid 3748, setsid, 03:04 EST run) dead by
  08:07Z — same ~1-min death as #10/#11/#12. The watchdog's
  relaunch path remains broken; only runners launched from a long-lived
  tracked background session survive.
- Manual relaunch pid 3996 (setsid, tracked session): alive 2:38+
  at 08:10Z, scored high__0__partial__r3 via EVAL-ONLY
  (wauc 0.7272554281181509, cum $82.396351), now on
  high__1__partial__r3. Spend $82.40 of $110.
- CORRECTION to the watchdog's carried flag: the $8.85944275
  high__1__partial__r2 charge IS in tmp/acct2_spend.txt (appended
  manually 05:18Z with dedupe key in acct2_charged.txt); cum
  $82.396351 already includes it. Do NOT re-add at PILOT_DONE
  reconciliation — the dedupe key prevents it, but the flag itself
  is stale.

## 2026-12-03 09:06Z — PILOT COMPLETE (30/36 design cells); root cause of the 6 GIVEUPs
- Runner exited ALL PHASES COMPLETE 08:51:58Z, cum $89.460708 of $110.
  PILOT_DONE exists; watchdog removing itself. COST_LEDGER.csv
  reconciled: 38 pilot rows, $89.46, matching acct2_spend.txt.
- Scored design cells: 30/36 (R=1 12/12, R=2 10/12, R=3 8/12).
  The watchdog's "31 of 36" counts the out-of-scope max-probe row.
  The sigma-probe subgrid (folds 0/1, 8 cells) is COMPLETE at R=3.
  Fold 2 is thin: R=1 only (medium), R=2 for medium only.
- GIVEUPs (6, all fold 2): high__2__r2, high__2__partial__r2,
  medium__2__r3, medium__2__partial__r3, high__2__r3,
  high__2__partial__r3. Root cause is the ACCOUNT, not the API:
  the runner's embedded account-2 surrogate returns 401
  (expired); a fresh surrogate authenticates but the API answers
  400 "Your credit balance is too low" — account 2 cannot spend.
  The CLI died at startup (synthetic stop, 0 tokens, exit 1, 8s)
  and the runner burned its 2 attempts per cell in ~2 min.
- run_pilot.sh now holds a fresh account-2 surrogate (fetched
  09:0xZ), but it cannot spend until the
  account is topped up. Retry of the 6 cells (~$13-21 by the
  observed cell costs) needs either an account-2 top-up or
  Omid's approval to use account 1 ($31.46 remaining).
  Awaiting Omid's decision; analysis can proceed as-is on the
  8-cell R=3 subgrid.
