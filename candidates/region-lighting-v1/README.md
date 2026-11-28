# Independent region + lighting candidate

**Built and offline-tested; NOT activated, board-qualified or site-calibrated.**
Nothing here is imported by the running production/summit launchers. The example
config is deliberately unapproved, has illustrative zone coordinates and IDENTITY
white balance. It is not a recommended calibration for the current yellow lights.

## What is implemented

- Region-only localisation/pose reuse, before MLA work. Blue occupancy is cheap;
  expensive localisation/tracking is restricted to the exit rectangle. The whole
  padded PCB crop must be inside the inner entry rectangle for two consecutive
  frames. Active tracking can use the larger exit rectangle. Leaving it, stale/
  reversed timestamps, colour/pose failure or ambiguity clears state immediately.
- A second plausible substrate in the region invalidates even a cached pose.
  PCBs outside the region do not compete in global candidate selection. This is
  **one inspection zone**, not three simultaneous models or PCB identification.
  Region visit IDs are not persistent board identities or unit counts.
- Fixed per-channel BGR white balance, with `off`, `localization` or `both`
  scopes. The calibration helper uses an operator-selected neutral patch, rejects
  dark/clipped/nonuniform patches and gains outside [.5,2.5], and always emits an
  unapproved draft. No adaptive per-frame grey-world gains. In `both`, correction
  happens on the crop BEFORE letterboxing, so pad114 stays114.
- Original camera H264 and source NV12 hashes are unchanged. Model boxes map back
  through the crop transform to the original exact-matched source frame.
- Actual model-call counts/rates exclude UNKNOWN, entering and outside-region
  loops. Camera, receiver and browser rates are separate. Board rates are explicitly
  **session averages**, not a rolling instantaneous rate or optical latency.
- An independent copy of the summit dashboard, default port8089, discovers ONLY
  `local/candidate-runs`. Its headline uses board model-call telemetry, not rendered
  image counts; success polling uses25ms rather than150ms. Existing freshness and
  exact-frame guards remain. There is also a diagnostic zone-overlay viewer.
- A bounded candidate launcher and optional sequential supervisor. The supervisor
  shares the original supervisor lock, preserves20..300s child bounds and requires
  confirmed cleanup for renewal. Defaults to TWO sessions for later acceptance.
  No new service, autostart, selector or automatic deployment.
- Hash manifest verification before any candidate board launch. The existing
  model/native files are referenced read-only from `deployment/portable-v1`, not
  rebuilt or modified. Native input packing/parity and model thresholds remain
  unchanged. Diagnostic confidence.05 is NOT a production accuracy endorsement.

The source copies are intentional isolation snapshots, not a shared SDK refactor.
They must not be silently kept in sync with other experiments. A later promotion
should review the candidate against the then-current runtime, not overwrite it.
No edits were made by this task to `vision_sdk/`, `runtime/launcher/`, root
launchers, `frontend/`, production selectors, frozen payloads or live processes.

## Safe now: offline tools

From repository root, use an interpreter with NumPy/OpenCV (the existing Mac
`local/host-env/bin/python` works). No install into that active environment is needed.

Verify the candidate and the unchanged portable package:

```sh
python3 -B candidates/region-lighting-v1/verify.py
python3 -B deployment/portable-v1/verify.py
```

Read completed-run throughput evidence without a receiver/camera connection:

```sh
python3 candidates/region-lighting-v1/analyze_runs.py \
  local/runs/summit-1794892982804561000 \
  local/runs/summit-1794893299393476000 \
  local/runs/summit-1794893616079997000
```

Use **existing saved footage/images**, never an RTSP URL. First copy
`config.example.json` to `local/candidate-trial.json` and set entry/exit coordinates
from an actual full1280x720 image. Keep `approved_for_trial:false`. Entry is inner,
exit is outer; the padded crop, not just the centre, must fit. If the three boards
are different designs, model compatibility still requires separate validation.

Calibrate with a genuinely neutral physical patch (replace the illustrative patch
coordinates below; do NOT assume an arbitrary background is neutral):

```sh
local/host-env/bin/python candidates/region-lighting-v1/calibrate.py \
  --image local/reference-under-current-lights.png \
  --neutral-xyxy 20 20 80 80 \
  --config local/candidate-trial.json --output local/candidate-calibrated.json

local/host-env/bin/python candidates/region-lighting-v1/replay.py \
  --input local/saved-turntable.mp4 --config local/candidate-calibrated.json \
  --output local/region-replay-01 --lighting-ablation --compare-full-frame
```

All output destinations must be NEW. Replay accepts local video, one image or a
sorted image directory; image sequence timestamps default to30FPS (`--fps` can
change this). It is bounded to3000 frames by default. `--save-every 30` saves zone/
pose overlays and exact prepared BGR PNG model inputs; `--save-every 0` saves only
JSON evidence. It NEVER runs inference: compare localisation/preservation first,
then evaluate model predictions during labelled offline/controlled board testing.
`localization` and `both` have identical localisation by construction; differences
in model-input pixels are saved but model accuracy is not measured by this tool.

Replay never updates calibration/thresholds automatically. Real footage must cover
all three boards over several turns, partial entry/exit, two boards in the zone,
empty plate, blur, glare and the declared present/missing states. Distinguish
ordinary region exclusion from UNKNOWN; both mean no component decision. Crop
boundary/support failure can still be UNKNOWN during partial entry. This fails
closed rather than inventing an inspection.

No current-site images or recordings were available locally during implementation.
Do not start a second camera graph to obtain them while the presentation runs.

## Verification performed

- 39 candidate Python tests: config/calibration guards, LUT bytes, pad114, no
  localisation on an empty gate, debounce/hysteresis, exits/gaps, ambiguity during
  cached tracking, three-PCB isolation, global coordinates, skipped model calls,
  original-source publication, CLI refusal, replay and calibration outputs.
- 5 candidate Node tests: rates, exact-frame freshness and independent stale clearing;
  original dashboard/recovery tests also pass (25 total Node tests).
- Broader isolated Python test environment:460 pass, one fails because `onnx` is
  absent (`test_export_six_heads_finds_heads_without_exact_node_names`), not because
  of a candidate assertion. No packages installed into the active host environment.
- Existing frozen portable payload:55 hashes pass unchanged.
- Synthetic36-frame yellow-cast, three-PCB replay: full-frame selector ambiguous on
  all36; region candidate produces13 located,1 entering,3 outside and19 UNKNOWN
  (partial framing/support), identically across lighting scopes. Synthetic neutral
  calibration derives BGR gains[1.6667,.8333,.8333]. This does NOT demonstrate a
  lighting accuracy improvement or board FPS. Local evidence:
  `local/candidate-evidence/synthetic-replay/report.json`; representative overlay
  `localization-000018-overlay.jpg` visually checked.
- Repository-wide ripwire quality scan is NOT green: intentional isolated copies
  trigger duplication, with additional findings in concurrent unrelated work.
  RegionPreprocessor contract scan found no incompatible callers but has no
  baseline for this new candidate. Browser-rendered review, actual board/native
  execution, camera/network/renewal/soak tests and current-lighting accuracy remain
  pending. UI detector's sole warning is the inherited, intentionally src-less,
  hidden/reconnecting live-preview image in the copied summit page.

Focused tests (system Python has pytest/OpenCV; launcher subprocess uses existing
host env, with no board contact):

```sh
python3 -m pytest tests/test_region_lighting_candidate.py -q
node --test tests/region_lighting_candidate.test.cjs tests/dashboard.test.cjs tests/recovery.test.cjs
```

## LATER ONLY: controlled switchover

**Do not execute this section during the current display.** Approval means a
reviewed COPY of configuration, not setting the example's flag blindly.

1. Obtain owner approval and saved current-lighting footage. Review zone, all three
   PCB designs/states and the off/localization/both comparison. Keep `localization`
   scope unless corrected model-input accuracy has separately been demonstrated.
2. Approve the reviewed config COPY (`approved_for_trial:true`) outside the sealed
   candidate. Verify both manifests. Preserve the current startup command/profile.
3. Explicitly stop the current presentation supervisor via its owner terminal.
   Confirm exact-owned worker cleanup and free decoder. No `pkill`, service restart,
   camera-setting changes or automatic takeover. The candidate refuses a busy board.
4. First run one60s candidate session, with a NEW output directory:

```sh
local/host-env/bin/python candidates/region-lighting-v1/run_coordinate_browser.py \
  --credentials local/private-link.json --ask-password \
  --preprocessing-config local/candidate-approved.json --confirm-idle-board \
  --output local/candidate-runs/region-trial-01 --seconds 60
```

Use the diagnostic panel printed by the launcher to inspect zone overlays. Candidate
RTP/metadata ports are5110/5112, separate from production5010/5012. Board decoder
ownership is still EXCLUSIVE despite different ports. After a clean single run,
start the candidate summit page separately (not the old displayed browser tab):

```sh
python3 candidates/region-lighting-v1/frontend/serve.py --port 8089
```

Select **Live receiver** explicitly; simulation is not live validation. It discovers
only candidate session records. Only after the first trial succeeds, test two
renewals via the candidate supervisor (same original safety lock):

```sh
local/host-env/bin/python candidates/region-lighting-v1/supervise.py \
  --config local/private-link.json --ask-password \
  --preprocessing-config local/candidate-approved.json --confirm-idle-board \
  --seconds 300 --max-sessions 2
```

Check exact source-frame matching, no stale overlays, ORIGINAL camera colours,
known component states, all entry/exit cases, ambiguity/UNKNOWN, zero host/worker
errors and RTP gaps, distinct model-call vs loop vs browser rates, actual on-zone
calls/s and inspections per pass. Outside-region time legitimately lowers the
session-average model-call rate. Only then consider explicit `--max-sessions 0`.
No15FPS guarantee is made; the board must be measured in the real scene.

Rollback: Ctrl+C the candidate owner process, confirm cleanup, then use the saved
original supervisor command/profile and existing display page. Nothing selected or
frozen was replaced; do not start both workers at once.
