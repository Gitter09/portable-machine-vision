# Current-lighting image capture from the existing production receiver

Owner requested use of the active production stream, without opening a second
camera/decoder graph. Saved43 original-colour host JPEGs at1280x720 under:

`local/lighting-capture-20261117-063303/`

This is historical, machine-local evidence. The images, metadata, and capture
script are not included in a clean Git clone.

- `images/`:43 unchanged JPEG responses from the existing host receiver.
- `metadata/`:one JSON per image with complete inspection metadata, receiver ID,
  original source-NV12 fingerprint, capture time and JPEG SHA256/size.
- `capture.json`:sampling policy, saved-image inventory, before/after receiver stats
  and all failed attempts.
- `image-audit.json`:decode/resolution checks and explicitly non-calibration colour
  statistics.
- `contact-sheet.jpg`:nine representative samples across rotations, visually checked.

Capture used only loopback HTTP GETs through the already-running dashboard bridge
at127.0.0.1:8088:one metadata request and one existing-frame JPEG request per saved
sample, at a target1Hz for60 attempts. No RTSP/SSH/UDP socket, board process,
additional decoder, camera setting, supervisor command or display reload was used.
The script is retained locally at `local/capture-production-lighting.py`; it writes
new timestamped local evidence only and never retries by starting a camera pipeline.

The first43 attempts saved distinct fresh matched source images. The next two had
no fresh match, and the final15 returned503/no running receiver. At the subsequent
read-only status check the dashboard reported `stopped-by-presenter` and
`receiver_available:false`. No restart or recovery intervention was attempted by
this capture task. The before-stat snapshot showed~30.02 decodedFPS, zero RTP gaps
and no host errors; after-stats were unavailable, so no continuous no-drop or
zero-impact performance claim is made across the whole capture window.

Saved metadata contains32 UNKNOWN and11 located samples; these are crop-selection
statuses, not labelled component accuracy. JPEGs are produced before browser
annotations; they are original-colour but lossy, not lossless raw calibration data.
The image content shows three blue PCBs on a glossy light turntable, with pronounced
specular glare and directional shadows. Whole-frame median BGR ranges156..161 /
154..158 /150..156 are scene-biased and MUST NOT be converted into automatic
white-balance gains. The turntable's physical neutral colour and a diffuse, unclipped
reference patch still need operator confirmation before calibrating fixed gains.

These images now support offline region/lighting experiments. Do not use their1Hz
sampling to validate optical-flow continuity, actual board FPS, per-pass inference
counts or independent physical-state accuracy. The sealed
[region/lighting candidate](region-lighting-candidate.md) remains unmodified,
unapproved and unactivated; no correction was applied to production or the saved
originals.
