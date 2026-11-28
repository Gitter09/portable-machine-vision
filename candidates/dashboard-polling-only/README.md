# Dashboard successful-read polling experiment

Independent snapshot of the working production `frontend/`, NOT derived from any
region/lighting candidate. Trial was accepted by the owner and the single polling change is now promoted.
The8093 test server was stopped; production processes were not restarted.

## Exact scope

- `recovery.js`: return zero delay when `failures === 0`.
- `serve.py`: default loopback port8093 and resolve discovery to the repository's
  existing `local/runs` (rather than a candidate-relative directory).
- All other frontend files/assets are unchanged. No streaming redesign, ROI,
  lighting, inference, SDK, board graph, model or supervisor changes.

The existing tick still awaits the entire live update before scheduling its
successor. Browser timers may clamp zero to a small delay. Failure delays remain
300,600,1200,2400,3000ms and capped at3000ms. Duplicate suppression, source-switch
cancellation, image/metadata matching and stale-result watchdogs are unchanged.

## Offline regression tests

From repository root:

```sh
node --test tests/dashboard.test.cjs tests/dashboard_polling_only.test.cjs
```

The candidate suite reuses the complete existing dashboard contracts, verifies
no successor is scheduled until a live update completes, checks zero successful
delay and unchanged failure backoff, and asserts the narrow diff from production.
These are offline contracts, NOT measured live throughput/load acceptance.

## Independent A/B trial (manual, not started automatically)

```sh
python3 candidates/dashboard-polling-only/frontend/serve.py --port 8093
```

Open http://127.0.0.1:8093/ and select Live receiver. This discovers the existing
production receiver; it does NOT start another inference pipeline. Alternatively
pin a verified receiver origin with `--receiver http://127.0.0.1:PORT`.
Port collisions must fail; never stop another service to free a port.

Baseline at8088 is unchanged. Compare the same running receiver and scene, ideally
one active browser at a time so simultaneous viewers do not skew load. Record
inspection distinct-sequence display rate/age, request rate, host/browser CPU,
receiver FPS/errors and stale/disconnected recovery. Repeated metadata responses
are not new inferences. Keep the raw camera MJPEG rate separate from inspection
image update rate. Zero delay may poll unchanged results aggressively, especially
while paused; this experiment deliberately retains all existing behavior except
the successful-read floor. Stop the candidate/browser if load or receiver health
regresses. Verify recovery in an offline/mock receiver, not by interrupting
production. No board stop/restart or second decoder is required.

## Cutover / rollback

Owner-approved production cutover is complete. The production
patch is ONLY `if (failures === 0) return 0;` at the start of
`frontend/recovery.js`'s `retryDelay`, followed by regression tests and browser
reload. Do not copy this candidate's server defaults into production. Rollback
removes that single line and reloads the browser. The candidate server is stopped. Production now serves the same recovery.js;
existing browser tabs need a reload.
