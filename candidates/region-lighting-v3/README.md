# Streaming inspection-zone candidate v3 — NOT activated

Independent continuation of sealed `../region-lighting-v2`. No production files,
processes, board graph, camera feed or frozen assets are changed. V1/v2 stay sealed.
The same reviewed upper zone, model, thresholds, original colours and lifecycle
safety gates are retained. This version has **not** been tested on the board.

## What changed

- Main dashboard and diagnostic viewer use a persistent `/inspection.mjpg` stream,
  not a separate JPEG download for each metadata read. Host OpenCV draws the zone,
  component polygons and frame/status text on that result's **exact hash-matched
  image**, never on newer live footage. The separate original-colour live preview
  stays smooth and unannotated. This is a continuous stream of inspected frames;
  its FPS follows completed results, not necessarily the camera's30 FPS.
- Entry zone `[360,25,1000,300]`, exit `[320,0,1040,335]`. Multiple PCBs can remain
  visible; only a fully contained, unambiguous PCB qualifies. Outside, entry and
  UNKNOWN produce no component boxes. No threshold/ambiguity guard is weakened.
- Successful metadata reads have **zero application-imposed inter-read delay**.
  One read is awaited at a time. Failure backoff remains bounded150..3000ms.
  The production dashboard's150ms floor and v2's25ms successful-read floor are not
  present in v3. Browser event-loop/network scheduling is not a promised FPS.
- Stream publication is event-driven on receiver progress. There is one latest
  rendered cache, no growing frame queue. Slow clients skip intermediate results.
  The host does the extra annotation/JPEG encode; actual CPU/load/FPS must be measured.
- Freshness expires after500ms: server sends a blank waiting frame, browser hides
  the stream, and findings clear. Stream failures reconnect with backoff; receiver
  changes and simulation selection release the previous stream. Outside/UNKNOWN
  are never component passes.
- Headline reports actual model calls/session elapsed time, not browser reads.
  Metadata polling, camera FPS and independent physical-PCB throughput are different.
- Separate defaults: dashboard8091, board RTP5120/JSON5122, discovery under
  `local/candidate-stream-runs`. Different ports do NOT permit concurrent board graphs.

The inherited `OFFLINE.json`, `VISUAL_REVIEW.json` and site-study scripts describe
**v2's saved-image geometry/model study**, not a new v3 visual/hardware acceptance.
The copied v2 numerical/board worker logic is unchanged. Only host/display streaming,
receiver notifications, candidate ports and optional local replay are new.

## Independent local test — no board or production interruption

Verify the sealed source and run offline tests:

```sh
./local/host-env/bin/python -B candidates/region-lighting-v3/launch.py --verify-only
PYTHONDONTWRITEBYTECODE=1 ./local/candidate-test-env/bin/python -B -m pytest \
  tests/test_streaming_zone_candidate.py -q
node --test tests/streaming_zone_candidate.test.cjs
```

Replay an **existing local video**, or the saved image directory, on loopback only:

```sh
./local/candidate-test-env/bin/python -B candidates/region-lighting-v3/replay_server.py \
  --input local/lighting-capture-20261117-063303/images --fps 1 --port 8092
```

This default exercises real region gating and streaming but calls **no model**.
For actual optional **CPU FP32 reference** calls on located crops, add:

```sh
  --model deployment/portable-v1/reference/yolo11n_fused.onnx
```

Use the candidate-test environment for optional ONNX Runtime; it is not installed
in the active host environment. No packages are installed/changed by this candidate.
Only existing filesystem inputs are allowed: no RTSP/HTTP/camera source is opened.
Original source cadence is retained;1Hz stills cannot establish live entry/tracking,
video continuity, accuracy or board speed. Source exhaustion deliberately expires
freshness; it does not loop stale boxes indefinitely. The replay's hash identifies
its JPEG, not a claim of compiled-board NV12 parity. Everything is labelled OFFLINE.

Open the diagnostic viewer at `http://127.0.0.1:8092/`. For the full isolated dashboard,
in a second terminal:

```sh
./local/host-env/bin/python -B candidates/region-lighting-v3/frontend/serve.py \
  --port 8091 --receiver http://127.0.0.1:8092
```

Open8091 and select **Live receiver** (the stream is explicitly labelled OFFLINE
REPLAY). Stop these two local processes with Ctrl+C. They never own the board lock.

## Future board test — not authorised by offline testing

Do NOT run while the active production owner holds the board. There is one shared
hardware decoder. Later, in an explicitly approved idle window, follow v2's clean
stop/remote-cleanup/native/physical-label/zone/soak qualification and rollback
procedure. V3 retains the same shared `local/summit-supervisor.lock`, explicit
`--confirm-idle-board`, remote busy refusal and guard lease; no automatic takeover.

The future bounded test command (documentation only; NOT run by this change):

```sh
./local/host-env/bin/python -B candidates/region-lighting-v3/launch.py \
  --credentials config/portable-link.json --ask-password --confirm-idle-board \
  --seconds 60 --output local/candidate-stream-runs/region-v3-smoke-01
```

Only after independent validation and explicit production approval should a live
cutover be considered. No autostart, production selection, model or SDK change.
