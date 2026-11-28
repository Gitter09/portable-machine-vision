# Streaming inspection zone v3 — isolated, no cutover

Owner requested continuous video with inspection-zone detection and removal of the
150ms successful-read guard, explicitly postponing any production cutover.
Implementation: [`candidates/region-lighting-v3/README.md`](../../candidates/region-lighting-v3/README.md).

## Behaviour

V3 continues sealed v2 without changing it: same site zone, original model colours,
model/thresholds and fail-closed geometry. Main and diagnostic inspection views now
consume continuous host-rendered MJPEG; zone/component overlays are burned into the
exact hash-matched inspected source image, never onto newer unannotated live video.
The smooth raw preview is retained separately. Result-stream FPS follows completed
inspection results, not necessarily camera FPS. UNKNOWN/outside/entry frames have no
component boxes; ambiguous in-zone PCBs still reject.

Successful metadata reads are sequential with zero fixed application delay (not150ms,
not v2's25ms). Failure retry backoff remains; this is not an unbounded parallel fetch
loop. Host stream generation is notified by receiver progress, retains one rendered
cache and does not queue old results. Metadata expiry clears browser findings/stream;
server expiry sends a waiting frame. Rendering/JPEG overhead is host-side and has not
been performance-qualified on a live board stream.

Dashboard8091, optional local replay8092, future board RTP5120/JSON5122 and separate
`local/candidate-stream-runs` discovery prevent accidental discovery of production
sessions. These do NOT remove decoder exclusivity or the shared supervisor lock.
V1/v2, current8088/8089 servers, active launcher/worker and frozen assets stay unchanged.

## Independent testing available now

`replay_server.py` accepts only existing LOCAL image/video paths and never opens a
board/camera/SSH connection. Optional FP32 ONNX runs on the CPU only; default is real
zone gating with no model calls. Replay is prominently labelled OFFLINE, including
on the candidate dashboard. End-of-input expires freshness. A1Hz still collection
cannot qualify live tracking/dwell or video continuity. Exact replay hashes identify
JPEGs; compiled NV12 parity is a separate future board gate.

Commands for standalone diagnostic/full dashboard replay and offline tests are in
the candidate README. No replay/server is left running by implementation validation.
Independent board testing still needs a later explicitly approved idle window; a
second graph cannot coexist with production on the same decoder.

## Verification and limits

- Full Python suite:491 passed (one existing FastAPI/httpx deprecation warning).
- Node dashboard/recovery/v1/v2/v3 suite:38 passed.
- New host tests exercise real loopback multipart HTTP and dashboard proxying,
  repeat hashes/new sequences, bounded cache, exact-source lookup, UNKNOWN clearing,
  stale waiting frames, source changes, streaming errors and zero-delay successful
  reads with failure backoff. No production endpoint is used by these tests.
- Optional actual CPU FP32 smoke replayed a STATIC repeated saved image via a
  temporary local video: entering→located, up to3 candidate boxes, no replay errors.
  This verifies wiring only, NOT real motion, accuracy, board speed or15 inspections/s.
- Repo quality-delta is not green: immutable candidate snapshots add clone findings
  alongside pre-existing/concurrent findings. No unrelated code was changed to silence
  them. New `InspectionStream` contract scan reports no incompatible callers.
- UI detector only reports the intentionally src-less, hidden reconnecting images.
  Functional DOM/HTTP checks are not actual rendered-browser acceptance. That and
  continuous motion, native execution, performance, known physical states, soak and
  stop/restart remain future gates. No15 FPS claim is made.
