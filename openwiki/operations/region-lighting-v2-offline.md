# Region/lighting v2: offline preparation complete, live window required

Owner requested completion of offline work before any further notification or live
cutover. Prepared a NEW sealed candidate under `candidates/region-lighting-v2`; v1,
frozen assets, active continuous source/process and dashboards8088/8089 are not
modified or restarted by this work. No new board/camera/SSH connection was opened.

Implementation, reproduction, exact trial/continuous commands and rollback:
[`candidates/region-lighting-v2/README.md`](../../candidates/region-lighting-v2/README.md).
Machine-readable evidence: `OFFLINE.json`, source-bound `VISUAL_REVIEW.json` and
`site-config.json` in that directory. Source JPEGs remain ignored/local-only.

## Offline decisions

- Selected upper diffuse arc: entry `[360,25,1000,300]`, exit
  `[320,0,1040,335]`. The entire padded crop must fit; live entry still requires two
  consecutive frames. Region-only seeds eliminate the blue background/poster from
  competition; multiple plausible in-zone substrates still reject, including while
  tracking. Entry/exit/gap/UNKNOWN clearing is fail-closed, not a component decision.
- Ran an eight-region static geometry sweep and three lighting modes on all43
  saved site JPEGs. Source hashes,1280x720 shape and reference class contract checked.
  Same bundled crop-trained FP32 ONNX, confidence.05/NMS.45/top100, no tuning.
- Chose **lighting off / identity model colours** for the first live trial. Two
  diffuse plate patches across43 images suggest only provisional BGR gains
  `[1.02996,1.00182,.96834]`, under the unconfirmed assumption that the plate is neutral.
  Spatial glare/shadows are prominent; global gains cannot recover missing detail.
  Localisation-only and both corrections reduced eligibility21→20. They remove a
  conflict but reject a visibly valid sample; no independent accuracy benefit is
  established. Correction stays available, not automatically activated.
- Integrated the REGION worker with the current continuous lifecycle: guard-owned
  worker marker,2s heartbeat/15s lease,120s startup/20s progress, disk guards,
  bounded JSONL/stdout/gap history and exact-owned-group cleanup. Retained a bounded
  first trial. Public `launch.py` uses the SAME active supervisor lock and refuses
  takeover before reading credentials. `--verify-only` takes no lock or socket.
- New dashboard defaults to8090;8088/8089 already belong to current display servers.
  Candidate-only session discovery supports continuous heartbeats past10 minutes.
  Copied current owner-selected viewport/floating-title layout, corrected board-call
  telemetry, fast polling and exact-frame region overlays. No live server reload.

`site-config.json` is approved for a CONTROLLED TRIAL after offline geometry review,
not production/physical acceptance or permission to start the board. Explicit
`--confirm-idle-board`, shared ownership and remote busy checks remain required.
The generic example remains unapproved. No autostart, production selector, service,
model, threshold, compiler contract or SDK change.

## Results and limits

| Static saved-image treatment | Located/eligible | Outside | UNKNOWN |
|---|---:|---:|---:|
| Original full-frame cold selector |4|0|39|
| Upper region, lighting off |21|7|15|
| Upper region, localisation correction |20|5|18|
| Upper region, correction also to model |20|5|18|

This is static geometry eligibility, not live FPS, inspection yield or accuracy.
Production capture metadata has11 located frames because pose reuse/state differs
from cold static selection. Analysis never fakes30Hz timestamps between1Hz images:
static comparison uses fresh trackers/entry_frames1, while live remains entry_frames2.
A synthetic temporal shift sequence separately tests entry/flow invariants.

Visually reviewed all21 eligible baseline crops: IC/terminal sites are inside the
crop, and three observed component configurations occur. Source-bound image-level
visual labels are provisional AGENT review, not operator-confirmed physical labels,
box annotations or independent part-level acceptance. At fixed diagnostic settings:

- Off:20/21 exact class-set agreements with that provisional review. Sample30 has
  an extra Terminal_Fail candidate(.259) alongside a visibly present terminal;
  dashboard correctly treats that as Conflicting/UNKNOWN, not a pass.
- Localisation-only and both:20/20 conditional agreements, but both reject sample20,
  a visibly both-present crop. Do NOT omit that coverage loss or claim100% accuracy.
- 61 CPU FP32 model calls per final study; not execution of the compiled MLA/native
  stream. No post-hoc confidence change, relabelling to fit predictions or retraining.

Local evidence:
`local/candidate-evidence/site-study-v2-reviewed/{report,predictions}.json`,
`local/candidate-evidence/site-study-v2/all-eligible-crops.jpg` (visually checked).
The selected region follows the captured camera pose, not a universal PCB ROI.

## Validation

- 481 Python tests pass, including all previously dependency-blocked ONNX export
  tests. Test-only ONNX installed into isolated `local/candidate-test-env`, NOT the
  active host environment. One existing FastAPI/httpx deprecation warning remains.
- 30 Node tests pass; the actual v2 copied dashboard separately passes25 functional
  DOM/state/HTTP/rate/zone/recovery cases. Mocked Gst/MLA integration covers bounded
  and continuous region workers, model-call gating and original raw publication.
- Local disposable subprocesses cover combined guard EOF/expiry/stall/signal cleanup;
  lock rejection, bounded retention and heartbeat discovery are tested without the
  current supervisor/board. Frozen55-file and v1 sealed44-file verification pass.
- Numeric packing/transform/tracker source snapshots stay byte-identical to v1;
  production native/model assets are read-only dependencies checked by manifest.
- Static quality gate remains non-green due to deliberate source snapshots and
  unrelated concurrent findings; not suppressed. New host lease scan reports no
  incompatible callers, but has no historical baseline for this new subtree.
- Browser DOM/HTTP checks pass; actual rendered screen acceptance remains live-window
  work. Orca was not running and was not opened over the presentation. UI detector
  warning is the inherited intentionally src-less reconnecting preview image.

## Only remaining step: planned live validation / cutover

1. Owner approves the window; stop CURRENT continuous owner cleanly and confirm
   remote worker/guard/decoder cleanup. No automatic takeover or broad kills.
2. Run v2's bounded60s trial. Check native packed-byte/head preflight, full component
   coverage, known physical states, zone transitions/ambiguity, exact-frame overlays,
   camera smoothness, errors/gaps and located processing timings. Session-average
   calls/s legitimately includes time outside the zone; do not compare denominators
   as if it were full-frame continuous inference.
3. After confirmed cleanup, run v2's guarded continuous mode and dashboard8090; switch
   the actual screen only after rendered/live acceptance. Check unchanged worker
   beyond300s, physical labels, real optical-flow/dwell behavior and stop/restart.
4. On failure, stop only v2, confirm cleanup, restart the unchanged original
   `run-continuous.py` with the original private profile and return the screen to8088.

No live model/board/FPS/native/soak qualification can be inferred from1Hz lossy JPEGs.
No further offline setting change is required before this controlled trial.
