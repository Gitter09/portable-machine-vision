# Uninterrupted portable candidate

## Independent region/lighting integration prepared, NOT activated

`candidates/region-lighting-v2` now combines region-before-model selection and explicit
model-call telemetry with a snapshot of this continuous lease/progress/retention
policy. It shares this owner's lock, retains a bounded first trial and defaults to
a separate8090 dashboard/candidate session root. Preparation used only saved site
images/local fixtures; this active continuous runtime was not modified or restarted.
See [offline evidence and later cutover/rollback](region-lighting-v2-offline.md).

## Status and boundary

`run-continuous.py` is an opt-in **live-started candidate**, not a promotion of
the frozen production release. On2026-11-17 the owner approved switchover: the old
renewal supervisor stopped with worker/session stopped, exit0 and no worker errors;
board idle was confirmed, dashboard8088 reloaded, and the continuous worker started.
Session `local/runs/continuous-20261117-063604-033319/` is active with matching live
frames and fresh heartbeat. No live link-loss/stop-restart trial or uninterrupted
soak acceptance is yet claimed. There is no hot migration of an already-running
board graph: switching requires one controlled stop/start.

The root entry point verifies all55 frozen payload files, creates a separate
candidate under ignored `local/continuous-candidates/<timestamp>/`, and applies
exact-anchor adaptations there. It records adapted file hashes in `CONTINUOUS.json`.
Frozen `deployment/portable-v1`, shared SDK, models, numerical transforms, original
root launcher and selected Windows production release are not edited. Anchor drift
aborts candidate preparation rather than silently patching an unknown runtime.

## Prepare without interrupting inspection

```sh
./local/host-env/bin/python -B run-continuous.py --prepare-only
```

This only verifies/copies/builds host files. It does not authenticate to the board,
start a graph, signal a process or take the active supervisor lock. Do not repeatedly
prepare candidates indefinitely: each copy consumes host disk and is not auto-deleted.

## One-command Mac start

After completing the private-link and host-environment setup, run
`./start-inspection.sh` from the repository root. It checks board SSH reachability,
starts or reuses the loopback dashboard on8088, opens the browser, then launches
this continuous runner with a prompted password. It refuses to replace an unrelated
8088 listener, and the shared owner lock plus remote busy check prevent a duplicate
inspection graph. Ctrl+C requests exact-owned-worker cleanup; only a dashboard
started by the script is stopped at exit. Choose **Live receiver** in dashboard
settings if necessary. If direct Python SSH returns `No route to host` on macOS,
the generated continuous candidate retries through source-bound macOS `nc`;
SSH host-key pinning and authentication are unchanged. This remains manual operation: no autostart, automatic
recovery or board connection/physical-accuracy qualification is implied. See the
[Mac runbook](summit-runbook.md#one-command-mac-start).

## Switch only after explicit operational approval

1. Stop the existing renewal supervisor using Ctrl+C in its controlling terminal.
   Wait for its exact-owned-worker cleanup and terminal worker/session evidence.
   Do not kill arbitrary board processes or start a second decoder graph.
2. Restart the existing dashboard server once with the new `frontend/serve.py`.
   It supports heartbeat discovery for sessions older than10 minutes. The existing
   Python server must reload code; refreshing just the browser is insufficient.
3. Start in a foreground Mac terminal:

   ```sh
   ./local/host-env/bin/python -B run-continuous.py \
     --config config/portable-link.json --ask-password
   ```

   The existing private profile pins board identity; the password is prompted and
   placed only in a private temporary profile, removed on normal exit. An existing
   SSH key profile also works. No new SSH keys or board services are installed.
4. Select Live receiver at `http://127.0.0.1:8088`. It discovers the continuous
   session without a fixed receiver-port edit. Keep Mac awake and on power.
5. Ctrl+C requests exact-owned-worker cleanup. Inspect `session.json`, `worker.json`,
   receiver statistics and board process state before any restart. Lost SSH means
   remote cleanup cannot be immediately proven; wait for the lease guard and check.

A shared `local/summit-supervisor.lock` prevents this entry point from running
alongside `run-summit.py` in the same checkout. The original remote busy check
remains. Other clones/ordinary launchers are not covered by the local lock.

## Continuous lifecycle (no overall duration)

- The candidate worker loop has no duration stop or periodic reinitialisation.
- A separate board-side `continuous_guard.py` owns the exact worker process group.
  SSH stdin carries a lease pulse every2 seconds, never a shell command. Missing
  pulses for15 seconds or SSH EOF stops that worker. The guard sends SIGINT, allows
  up to8 seconds for cleanup, then SIGKILLs/reaps its owned group if still stuck.
- A worker that produces no inspection progress for20 seconds stops; initial SDK
  startup has a120-second progress grace. Host metadata progress has corresponding
  startup/stall deadlines. UNKNOWN frames count as progress, not model calls/pass.
- Host free disk below2GiB or board free disk below512MiB stops the candidate.
  These are resource guards, not a scheduled inspection timer.
- No automatic retry after failure is added: inspect cleanup/evidence before restart.
  A host/board power loss, kernel hang or uninterruptible driver call can exceed
  cleanup guarantees; this is not a safety-rated watchdog or always-on service.

## Bounded retention and discovery

Board `frames.jsonl`, `published.jsonl` and worker diagnostic output rotate at
8MiB per segment, with2 backups each (about72MiB total for those three streams).
Rotation discards oldest diagnostic history deliberately; this is not a complete
production archive. Frame/published logs downloaded at exit contain only their
current segment; backup segments remain on the board. There is no automatic
retention/deletion of old job directories or prepared candidates.

The receiver keeps90 image frames, at most30 optional raw frames, and4096 timing-gap
samples. Host session and receiver JSON are atomically replaced every2 seconds.
The dashboard accepts a continuous record only while its heartbeat is at most15
seconds old, regardless of session start age. Existing bounded-session discovery
retains its600-second start-age rule. Exact matching, stale clearing and UNKNOWN
semantics are unchanged.

## Verification and required physical acceptance

```sh
python3 -B -m pytest -q tests/test_continuous_runtime.py \
  tests/test_dashboard_recovery.py tests/test_dashboard_server.py \
  tests/test_summit_supervisor.py
node --test tests/dashboard.test.cjs tests/recovery.test.cjs
./local/host-env/bin/python -B deployment/portable-v1/verify.py
```

Offline tests exercise heartbeat survival, EOF/lease expiry, signal stop, worker
startup/progress timeout, forced cleanup of an unresponsive owned child, bounded
log rotation, stale discovery and isolation from frozen files. They use disposable
local processes, never camera/MLA hardware.

Before qualification, run beyond10 minutes with the same worker PID/output and no
renewals, verify exact-frame matching and decode rates, then test Ctrl+C/restart,
Mac host death and Ethernet loss/restoration under supervision. Confirm decoder
release after each fault, no second graph, stale overlay clearing, stable board/host
memory and disk, then complete a longer known-specimen soak. Do not label an offline
pass or smooth UNKNOWN stream production accuracy/continuous qualification.
