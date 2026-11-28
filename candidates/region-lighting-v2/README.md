# Site-reviewed region candidate v2 — await live cutover

**Offline preparation complete. Not activated or production-qualified.**
This independent version preserves sealed v1, frozen portable assets, the ACTIVE
continuous launcher/worker, and the displayed8088/8089 dashboards. No production
server, camera, decoder, SSH session, ownership lock or board job was opened/stopped
by this offline phase. Read-only local fixtures and saved images were used.

## Decisions completed offline

1. **Use the upper diffuse arc.** Entry rectangle `[360,25,1000,300]`, exit rectangle
   `[320,0,1040,335]` in original1280x720 coordinates. Complete padded PCB containment,
   two consecutive entry frames, bounded pose reuse and immediate exit/ambiguity
   clearing remain mandatory. The selected crop contains the visible IC/terminal
   sites in all21 eligible saved snapshots, visually checked. This is not a labelled
   bounding-box coverage score or a count of independently inspected physical units.
2. **Keep model colours unchanged for the first live trial.** The43 JPEGs have
   spatial glare/shadows; an assumed-neutral diffuse plate reference suggests only
   BGR gains~`[1.030,1.002,.968]`, not a strong yellow-cast correction. Tested off,
   localisation-only and both on the same images and same FP32 model. Correction
   reduced static eligibility21→20; it removed one conflicting prediction but also
   rejected a visually valid both-present crop. That is insufficient grounds to
   change model colours or declare an accuracy improvement. Default is `off`,
   identity gains; the correction implementation remains available as an explicit
   experimental option. No HSV/threshold/model/quantisation tuning was performed.
3. **Keep continuous lifecycle, not periodic renewal.** Combined the region worker
   with a snapshot of the active lease guard:2s host pulses,15s lease,120s startup,
   20s metadata/worker progress, disk guards, exact owned-group cleanup and bounded
   logs/history. A guard-only environment marker additionally prevents accidentally
   running an unguarded zero-duration worker. A bounded60s validation mode remains.
4. **Keep actual rates separate.** Board model calls exclude UNKNOWN/outside/entry
   loops. Headline is the actual session-average model-call rate, NOT browser draws.
   Camera/metadata/browser rates remain diagnostic fields. Region exclusion lowers
   session-average calls/s by design; compare located processing timings separately,
   not against full-time15FPS as if both denominators were identical.
5. **Candidate UI uses8090**, not occupied8088/8089. It discovers only
   `local/candidate-runs`, including old continuous sessions with fresh heartbeats.
   It preserves the owner's current floating-header/viewport-height layout. Zone
   lines are drawn only on exact-matched inspection snapshots; outside/entering and
   UNKNOWN are explicit and never component passes. Original live H264 stays
   unannotated and unchanged. Candidate RTP/metadata use5110/5112; the board decoder
   is still exclusive despite different ports.

`site-config.json` is geometry-reviewed **for a controlled trial only**. Its
`approved_for_trial:true` does not authorise starting anything: the public entry
still requires `--confirm-idle-board`, shares the active continuous supervisor lock,
refuses a busy board and never displaces an owner. Production acceptance is pending.
`config.example.json` remains a generic unapproved placeholder. Do not use it as
venue calibration. Site configuration is tied to the captured camera pose/lighting.

## Evidence and honest limits

[OFFLINE.json](OFFLINE.json) pins capture/model/report hashes, the eight-region
sweep, lighting sensitivity results and provisional visual review. Source evidence:

- `local/lighting-capture-20261117-063303/`:43 distinct original-colour1280x720 host
  JPEGs with source identity/JPEG hashes. Originals were not edited.
- `local/candidate-evidence/site-study-v2-reviewed/report.json` and
  `predictions.json`:61 actual CPU FP32 calls, fixed confidence.05/NMS.45/top100,
  same bundled crop-trained ONNX used as the compiled model's reference.
- `local/candidate-evidence/site-study-v2/all-eligible-crops.jpg`:all21 eligible
  baseline crops/polygons, visually checked. Visual review is source-hash-bound in
  `VISUAL_REVIEW.json`; it is AGENT image-level judgement, NOT owner-confirmed
  physical state, reviewed bounding boxes or independent accuracy.
- `local/candidate-evidence/v2-python-tests.txt`:**481 Python tests pass**, one
  existing FastAPI/httpx deprecation warning. `onnx` was installed only into the
  isolated `local/candidate-test-env`; the ACTIVE host environment was not changed.
- `v2-node-tests.txt`:30 original/v1/v2 Node cases pass. The actual v2 copied
  dashboard also passes its25 DOM/state/recovery/rate/zone tests from its own cwd.
- Source/native packing code remains byte-identical to sealed v1; frozen portable
  all55-file verification and sealed v1 all44-file verification pass unchanged.
- Local subprocess tests verify combined guard EOF, lease expiry, stall and signal
  cleanup; mocked Gst/MLA tests exercise BOTH bounded and continuous region workers,
  only one model call for four statuses, and unchanged raw source publication.

Static cold localisation on the43 images (no pose reuse): full frame4 located /
39 UNKNOWN; selected region21 located /7 outside /15 UNKNOWN. This is a development
snapshot comparison, not5x live throughput, inspection yield or accuracy. The
production capture had11 located metadata frames because it also used pose reuse.
The21 eligible crops contain all three visibly observed component configurations.

Provisional visual class-set agreement:off20/21 (one terminal-present/missing
conflict at sample30, spurious Terminal_Fail score.259); localisation-only20/20;
both20/20. Correction loses sample20, a visibly both-present image. Conditional
20/20 does NOT establish superior accuracy; rejected/UNKNOWN images remain in the
43-image coverage denominator. No thresholds were changed to hide this conflict.
The UI reports conflicting class candidates as UNKNOWN/Conflicting, not a pass.

**1Hz JPEGs cannot establish video continuity.** Static comparison explicitly uses
one entry frame and a fresh tracker per image; the LIVE config still requires two.
Synthetic temporal shifts test the state machine, not real turntable optical-flow
performance. Actual native/compiled parity, board FPS, pose dwell/continuity, physical
labels, uninterrupted soak and original-screen/browser rendering require the live
window. Browser DOM/HTTP/state tests passed; no screenshot/rendered-browser claim is
made (Orca was not running and was not opened over the presentation). UI detector's
only warning is the inherited intentionally src-less reconnecting preview image.

Repository-wide ripwire quality is not green: deliberate immutable source snapshots
trigger clone findings alongside unrelated concurrent work. No live/shared code was
refactored merely to silence those reports. New host lease contract scan sees no
incompatible callers but has no historical baseline. These are not hardware gates.

## Safe offline verification / reproduction

From repository root:

```sh
./local/host-env/bin/python -B candidates/region-lighting-v2/launch.py --verify-only
python3 -B candidates/region-lighting-v1/verify.py
python3 -B deployment/portable-v1/verify.py

./local/candidate-test-env/bin/python -B -m pytest tests -q
node --test tests/dashboard.test.cjs tests/recovery.test.cjs \
  tests/region_lighting_candidate.test.cjs tests/offline_site_candidate.test.cjs
```

`launch.py --verify-only` takes no ownership lock, reads no private profile and
opens no socket. Candidate manifest verification also checks every referenced
frozen file plus the frozen manifest. No automatic installation is needed in the
running host environment. No public/captured images are uploaded anywhere.

Reproduce the saved-image analysis into a NEW output directory (needs local
OpenCV/NumPy/ONNX Runtime, not the SiMa SDK or board):

```sh
python3 -B candidates/region-lighting-v2/site_study.py \
  --capture local/lighting-capture-20261117-063303 \
  --model deployment/portable-v1/reference/yolo11n_fused.onnx \
  --review candidates/region-lighting-v2/VISUAL_REVIEW.json \
  --output local/candidate-evidence/site-study-recheck
```

The study tool never opens RTSP/SSH, accepts only existing local model/images,
validates source hashes/classes/shapes, and limits CPU model execution to one thread.
Its emitted config remains a DRAFT; the checked-in site config additionally records
completion of the agent's offline geometry review for a controlled trial.

## LIVE CUTOVER WINDOW REQUIRED — do not run until owner approval

Budget a short controlled validation window, not an invisible hot swap. There is
no supported way to run two board decoder graphs together. Do not combine this
with unrelated camera, model, threshold or host-network changes.

1. Use the current continuous owner's terminal to request Ctrl+C. Confirm worker/
   guard/session termination and decoder release. Do not use broad kill commands,
   delete the ownership lock, restart services or force-displace the current owner.
   Preserve the current startup/profile and the8088 presentation for rollback.
2. First run a BOUNDED60s candidate test, with a NEW output name:

```sh
./local/host-env/bin/python -B candidates/region-lighting-v2/launch.py \
  --credentials config/portable-link.json --ask-password \
  --confirm-idle-board --seconds 60 \
  --output local/candidate-runs/region-v2-smoke-01
```

   The candidate uses the original private board profile, pinned identity, frozen
   native library/model and existing route selection. It never edits that profile.
   Inspect the printed diagnostic panel during the run. Approve only if native
   packed-byte/head preflights pass, every DRAWN overlay has its exact source frame,
   known visible states/complete component sites are preserved, outside/ambiguity
   clear findings, video is smooth and worker/receiver/gap evidence is satisfactory.
   An error or unconfirmed cleanup stops the process; it does not renew blindly.
3. Once cleanup and that trial are confirmed, start the reviewed CONTINUOUS mode:

```sh
./local/host-env/bin/python -B candidates/region-lighting-v2/launch.py \
  --credentials config/portable-link.json --ask-password \
  --confirm-idle-board --continuous --seconds 0 \
  --output local/candidate-runs/region-v2-live-01
```

4. Start only the NEW dashboard server, leaving8088/8089 unchanged:

```sh
python3 -B candidates/region-lighting-v2/frontend/serve.py --port 8090
```

   Select Live receiver at8090, inspect the actual rendered page on the intended
   display, then explicitly switch the screen. In its settings verify board-call
   telemetry versus browser updates and inspect logs for UNKNOWN/exclusion rates.
   Do not infer15 calls/s from a fast GPU kernel or demand15 full-session calls/s
   while the region intentionally excludes many frames. Confirm the same worker
   survives beyond300s with fresh heartbeat and no renewal. Verify the owner-known
   present/missing specimens, glare rotations, entry/exit/overlap, stale clearing,
   exact matching, host load, shutdown and immediate restart before promotion.

Rollback: Ctrl+C the candidate OWNER, confirm owned cleanup/decoder release, then
restart the unchanged original continuous command/profile:

```sh
./local/host-env/bin/python -B run-continuous.py \
  --config config/portable-link.json --ask-password
```

Return the screen to8088/Live receiver. Never start the rollback worker before
candidate cleanup is proven. Missing SSH means wait for the lease and inspect board
state; do not assume success. No selector, service, frozen payload or original
launcher has been replaced, so rollback does not require rewriting runtime files.
